-- | Print the modules @tilia inplace all@ formats in each of the given
-- directories, one @DIR\tFILE@ line per module, with FILE relative to the
-- project root, using Tilia's own target resolution.
module Main (main) where

import Data.Foldable (for_)
import System.Environment (getArgs)
import System.FilePath (makeRelative)
import System.IO (hPutStrLn, stderr)

import Tilia.Cabal.Project (ProjectRoot (..), findProjectRoot)
import Tilia.Cabal.Target
  ( Target (..),
    componentsOfTarget,
    describeTargetProblem,
    filesOfComponents,
  )

main :: IO ()
main = do
  dirs <- getArgs
  for_ dirs $ \dir ->
    findProjectRoot dir >>= \case
      Nothing -> hPutStrLn stderr (dir <> ": no project")
      Just root ->
        componentsOfTarget root Everything >>= \case
          Left problem ->
            hPutStrLn stderr (dir <> ": " <> show (describeTargetProblem problem))
          Right components -> do
            files <- filesOfComponents root components
            for_ files $ \file ->
              putStrLn (dir <> "\t" <> makeRelative (prPath root) file)
