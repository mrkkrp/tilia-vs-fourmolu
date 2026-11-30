-- | Judge formatted modules against their inputs, with the same checks for
-- both formatters: oracle JOBS, where each line of JOBS is
-- @PACKAGE\tFILE\tINPUT\tOUTPUT@, PACKAGE the package's directory, FILE
-- the module's path in it, INPUT the module as written and OUTPUT the
-- module as formatted. Prints one JSON object per job.
--
-- @oracle --describe PACKAGE FILE@ prints the component that compiles a
-- module instead, which a one-module package reproducing it is made from.
module Main (main) where

import Control.Exception (SomeException, evaluate, try)
import Data.Aeson ((.=))
import Data.Aeson qualified as Aeson
import Data.ByteString qualified as BS
import Data.ByteString.Lazy.Char8 qualified as BL
import Data.IORef
import Data.Map.Strict qualified as Map
import Data.Text (Text)
import Data.Text qualified as T
import Data.Text.Encoding qualified as T
import GHC.Driver.DynFlags qualified as DF
import GHC.LanguageExtensions.Type qualified as LangExt
import System.Environment (getArgs)
import System.FilePath (normalise)
import System.IO (BufferMode (..), hSetBuffering, stdout)
import System.Timeout (timeout)

import Versus.Cabal
import Versus.Comments
import Versus.Cpp (Build (..), directivesOf, everyBranch)
import Versus.Flags (baseFlags)
import Versus.Program

main :: IO ()
main =
  getArgs >>= \case
    ["--describe", pkg, file] -> describe pkg file
    ["--comments", pkg, file, path] -> showComments pkg file path
    ["--build", jobs] -> judgeBuilds jobs
    [jobs] -> judgeAll jobs
    _ -> fail "usage: oracle JOBS | oracle --describe PACKAGE FILE"

describe :: FilePath -> FilePath -> IO ()
describe pkg file = do
  package <- readPackage pkg
  BL.putStrLn . Aeson.encode $ case componentOf package file of
    Nothing -> Aeson.Null
    Just c ->
      Aeson.object
        [ "main" .= (normalise file `elem` mainsOf c),
          "directories" .= directoriesOf c,
          "language" .= languageOf c,
          "extensions" .= extensionsOf c,
          "depends" .= dependsOf c
        ]

-- | Judge modules in the configuration of the real build only: each line
-- of JOBS is a job with a fifth field, the packages of the build's plan as
-- @name=version@ separated by commas.
judgeBuilds :: FilePath -> IO ()
judgeBuilds jobs = do
  hSetBuffering stdout LineBuffering
  ls <- lines <$> readFile jobs
  mapM_ (one . T.splitOn "\t" . T.pack) ls
  where
    one = \case
      [pkg, file, input, output, plan] -> do
        package <- readPackage (T.unpack pkg)
        let path = T.unpack file
            (flags, _) = componentFlags package path
            versions =
              Map.fromList
                [ (T.replace "-" "_" name, fmap (read . T.unpack) (T.splitOn "." v))
                | entry <- T.splitOn "," plan,
                  (name, v) <- [T.breakOn "=" entry],
                  let v' = T.drop 1 v,
                  not (T.null v'),
                  let v = v'
                ]
            defined =
              Map.fromList $
                [ ("__GLASGOW_HASKELL__", 910),
                  ("linux_HOST_OS", 1),
                  ("x86_64_HOST_ARCH", 1),
                  ("__LINE__", 0)
                ]
                  <> [ (T.takeWhile (/= '=') d, value (T.drop 1 (T.dropWhile (/= '=') d)))
                     | Just c <- [componentOf package path],
                       o <- cppOptionsOf c,
                       Just d <- [T.stripPrefix "-D" (T.pack o)]
                     ]
            value t = if T.null t then 1 else maybe 1 fst (readMaybeInteger t)
            build =
              Build
                { buildVersions = Map.insert "GLASGOW_HASKELL" [9, 10, 3, 0] versions,
                  buildMacros = defined
                }
        base <- baseFlags flags
        before <- readText (T.unpack input)
        after <- readText (T.unpack output)
        verdict <- case (base, before, after) of
          (Right df, Right b, Right a) -> guarded (programOf <$> checkBuild build df path b a)
          _ -> pure (Aeson.object ["verdict" .= ("unjudged" :: Text)])
        BL.putStrLn . Aeson.encode $
          Aeson.object ["pkg" .= pkg, "file" .= file, "build" .= verdict]
      _ -> pure ()
    readMaybeInteger t = case reads (T.unpack t) of
      [(n, "")] -> Just (n :: Integer, ())
      _ -> Nothing

-- | Print the lines of a module's comments as they are compared: whether
-- each is above the end of the imports, whether it is a Haddock, and its
-- text.
showComments :: FilePath -> FilePath -> FilePath -> IO ()
showComments pkg file path = do
  package <- readPackage pkg
  Right df <- baseFlags (fst (componentFlags package file))
  Right t <- readText path
  Right (raw, _) <- readHeader df file t
  let whole
        | DF.xopt LangExt.Cpp raw = either (const t) everyBranch (directivesOf t)
        | otherwise = t
  case commentsOf raw file whole of
    Left e -> putStrLn (T.unpack e)
    Right cs ->
      mapM_
        ( \c ->
            putStrLn
              ( (if commentInHeader c then "H " else "  ")
                  <> (if commentIsHaddock c then "D " else "  ")
                  <> T.unpack (commentText c)
              )
        )
        cs

judgeAll :: FilePath -> IO ()
judgeAll jobs = do
  hSetBuffering stdout LineBuffering
  packages <- newIORef Map.empty
  bases <- newIORef Map.empty
  ls <- lines <$> readFile jobs
  mapM_ (judge packages bases . T.splitOn "\t" . T.pack) ls

judge ::
  IORef (Map.Map FilePath Package) ->
  IORef (Map.Map [String] (Either String DF.DynFlags)) ->
  [Text] ->
  IO ()
judge packages bases = \case
  [pkg, file, input, output] -> do
    let pkgDir = T.unpack pkg
        path = T.unpack file
    package <- cached packages pkgDir (readPackage pkgDir)
    let (flags, matched) = componentFlags package path
    base <- cached bases flags (baseFlags flags)
    before <- readText (T.unpack input)
    after <- readText (T.unpack output)
    (program, comments) <- case (base, before, after) of
      (Left e, _, _) -> pure (unjudged ("the component's flags: " <> T.pack e), unjudged "")
      (_, Left e, _) -> pure (unjudged e, unjudged e)
      (_, _, Left e) -> pure (unjudged e, unjudged e)
      (Right df, Right b, Right a) -> do
        p <- guarded (programOf <$> checkProgram df path b a)
        c <- guarded (commentsReport df path b a)
        pure (p, c)
    BL.putStrLn . Aeson.encode $
      Aeson.object
        [ "pkg" .= pkg,
          "file" .= file,
          "matched" .= matched,
          "program" .= program,
          "comments" .= comments
        ]
  _ -> pure ()
  where
    unjudged :: Text -> Aeson.Value
    unjudged why = Aeson.object ["verdict" .= ("unjudged" :: Text), "why" .= why]

cached :: Ord k => IORef (Map.Map k v) -> k -> IO v -> IO v
cached ref k make =
  Map.lookup k <$> readIORef ref >>= \case
    Just v -> pure v
    Nothing -> do
      v <- make
      modifyIORef' ref (Map.insert k v)
      pure v

readText :: FilePath -> IO (Either Text Text)
readText path = do
  bytes <- BS.readFile path
  pure $ case T.decodeUtf8' bytes of
    Left _ -> Left "not valid UTF-8"
    Right t -> Right (T.dropWhile (== '\xFEFF') t)

-- | Run a check with a time limit, turning an exception or running out of
-- time into a verdict of its own.
guarded :: IO Aeson.Value -> IO Aeson.Value
guarded check = do
  r <- try (timeout 120000000 (check >>= \v -> evaluate (BL.length (Aeson.encode v)) >> pure v))
  pure $ case r of
    Left e -> failed (T.pack (show (e :: SomeException)))
    Right Nothing -> failed "out of time"
    Right (Just v) -> v
  where
    failed why = Aeson.object ["verdict" .= ("error" :: Text), "why" .= T.take 500 why]

programOf :: Verdict -> Aeson.Value
programOf = \case
  Same n -> Aeson.object ["verdict" .= ("same" :: Text), "configurations" .= n]
  Differs why -> Aeson.object ["verdict" .= ("differs" :: Text), "why" .= T.take 2000 why]
  Unjudged why -> Aeson.object ["verdict" .= ("unjudged" :: Text), "why" .= T.take 500 why]

-- | Compare the comments of every branch of the two modules.
commentsReport :: DF.DynFlags -> FilePath -> Text -> Text -> IO Aeson.Value
commentsReport base path before after = do
  hb <- readHeader base path before
  case hb of
    Left e -> pure (unread ("the input's flags: " <> e))
    Right (raw, _) -> do
      let cpp = DF.xopt LangExt.Cpp raw
          allOf t
            | cpp = either (const t) everyBranch (directivesOf t)
            | otherwise = t
      df <-
        if cpp
          then either (const raw) fst <$> readHeader base path (allOf before)
          else pure raw
      pure $ case (commentsOf df path (allOf before), commentsOf df path (allOf after)) of
        (Left e, _) -> unread ("the input " <> e)
        (_, Left e) -> unread ("the output " <> e)
        (Right b, Right a) ->
          let r = compareComments b a
           in Aeson.object
                [ "verdict" .= ("judged" :: Text),
                  "in" .= crIn r,
                  "out" .= crOut r,
                  "lost" .= fmap (T.take 300) (take 50 (crLost r)),
                  "lostCount" .= length (crLost r),
                  "gained" .= fmap (T.take 300) (take 50 (crGained r)),
                  "gainedCount" .= length (crGained r),
                  "reordered" .= crReordered r
                ]
  where
    unread why = Aeson.object ["verdict" .= ("unjudged" :: Text), "why" .= why]
