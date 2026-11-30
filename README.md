# Tilia against Fourmolu

This repository runs two Haskell formatters, [Tilia][tilia] at commit
`64a6dc14` and [Fourmolu][fourmolu] 0.21.0.0, over the same modules of
the same 5,000 Hackage packages, and judges what each writes with the same
independent checks. It holds the machinery and the per-tool results, not
the package sources or the formatted outputs: the scripts recreate those.

## The inputs

- `packages.txt`: the 5,000 packages, with exact versions. They are a
  seeded random sample of the Hackage packages whose latest release was
  less than two years old, leaving out packages that need `pkg-config` or a
  `Configure` build and taking at most two of each generated family
  (`amazonka-`, `gogol-`, `stratosphere-`).
- `index-state.txt`: the state of the Hackage index they were fetched at.
- Every `.hs` file of a package gets two empty lines appended before
  either formatter sees it, and each package gets a `cabal.project` with
  `packages: .` and `allow-newer: all` (or `packages: .` alone where that
  has no build plan).

## The set of modules

Both formatters are given exactly the same modules: the ones Tilia
attempted. Tilia formats the modules the Cabal components of a package
declare, which is what a build compiles; Fourmolu formats whatever it is
given. A module is in the set if Tilia wrote it, or declined it, or failed
on it, as its report names them, together with the modules of a package
whose whole run failed. `scripts/attempted.py` derives the set from a Tilia
run and checks it against Tilia's own target resolution
(`oracle/targets/Targets.hs`); `attempted.tsv` is the set itself.

## How each formatter runs

Both run outside any development shell, with only the system's GHC and
Cabal on `PATH` and caches of the run's own (`scripts/env.sh`,
`scripts/bare.sh`), with a limit of 2,400 seconds per package per pass.

- Tilia: `tilia inplace --check-ast --check-idempotence all` in the
  package, then `tilia check --check-ast --check-idempotence all` over the
  result (`scripts/tilia-one.sh`). The padding tells which files it wrote.
- Fourmolu: `fourmolu --mode inplace FILE` from the package's root, one
  process per module, with its defaults: its own AST and comment checks
  on, the package's `.cabal` file read, and a `fourmolu.yaml` of the
  package's if it has one. Then `fourmolu --mode check FILE` over each
  module it wrote (`scripts/fourmolu-one.sh`). Given files, Fourmolu exits
  with 100 or 102 whatever went wrong, so what went wrong is read from what
  it prints for each. Each of these processes runs on one core (`+RTS
  -N1`), which changes nothing but the time. Its time is measured
  separately with one process over all of a package's modules and its
  default runtime options, as its users run it
  (`scripts/fourmolu-time.sh`).

## The checks

The oracle (`oracle/`) judges every module either formatter wrote against
its input, in the same way for both. It reads the module's flags from its
component in the `.cabal` file, its conditionals settled for GHC 9.10.3 on
x86_64 Linux, with GHC's own flag reader.

- The program. The flags in force after the header pragmas must be the
  same. The imports must bring the same names into scope from each module,
  however they are merged or sorted, `hiding` lists included. The rest of
  the syntax tree, parsed by GHC's parser with Haddocks in it, must be the
  same up to what records only how something was written: positions,
  layout, punctuation, the spelling of literals, parentheses around
  constraints, Haddocks that say nothing, and the whitespace of Haddocks
  (Tilia's `syntaxDifference`, given everything but the imports).
- CPP. A configuration gives a value to everything the conditions of input
  and output ask about: whether a macro is defined, the version of a
  package, a number. Both modules are evaluated under every combination of
  values, up to 64, else under each value of each variable with the rest at
  their highest and at their lowest, so a formatter may restructure its
  conditionals as long as every configuration comes out the same. Where a
  configuration of the input does not parse, cpp expands the macros the
  module defines and the two are compared again, `__LINE__` held fixed. A
  configuration of the input that still does not parse is not judged.
- The comments. GHC's lexer reads the comments of every branch of input
  and output, and their lines are compared: delimiters, empty lines and
  runs of whitespace are normalised away, a Haddock's first line starts
  with its marker (`|` for both `|` and `^`), a marker a formatter escaped
  with a backslash reads as the marker, and header pragmas are left to the
  program check. Lines lost and gained are counted as a multiset; a lost
  line and a gained one alike enough, or one split in several, count as
  altered. Below the imports, where neither formatter sorts anything, they
  must also come in the same order: ordinary comments among themselves and
  Haddocks among themselves, as written, since where a Haddock goes is up
  to what it documents, which the program check covers.

## The categories

Every module of the set falls into exactly one, the first that applies:

1. **error**: the formatter could not read the module or failed (parse
   errors, exceptions, time-outs, or its own comment check), and wrote
   nothing.
2. **declined**: it refused the module on purpose and left it as written.
   Only Tilia declines; Fourmolu has no such outcome.
3. **broken**: the program it formatted differs from the input's, as its
   own check found (and wrote nothing) or as the oracle finds in what it
   wrote.
4. **not idempotent**: formatting its output again changes it, or fails.
5. **formatted**: written, or already formatted, and passing every check.

The results split **broken** by how it was found: by the formatter's own
check, with nothing written; by the oracle, in the code, in the one
configuration the real build sees or only in others; and by the oracle,
in Haddocks alone. Beside the categories, **comment defects** count the
modules it wrote whose comments were lost, gained, altered or reordered.
A module the oracle cannot read (its input does not parse under the
component's flags in any configuration) is counted on what the formatter
itself reported.

## Running it

It takes GHC 9.10.3 and cabal-install 3.16 on `PATH`, Nix for Tilia's
development shell, about 60 GB of disk, and about four hours on a 24-core
machine with 16 jobs: Tilia's run took 112 minutes, 80 of them one
package that ran out of time twice, Fourmolu's run one process per module
53, its timing run 10, and the oracle about 25 for each formatter.

```console
$ export VERSUS=/some/empty/directory
$ scripts/setup-cabal.sh $VERSUS/cabal       # the index at index-state.txt
$ scripts/fetch.sh                           # cabal get into $VERSUS/orig
$ scripts/build-tilia.sh
$ scripts/build-fourmolu.sh
$ scripts/build-oracle.sh
$ scripts/drive.sh tilia-one.sh
$ scripts/targets.sh
$ python3 scripts/attempted.py $VERSUS
$ scripts/drive.sh fourmolu-one.sh
$ scripts/drive.sh fourmolu-time.sh
$ scripts/drive.sh oracle-one.sh tilia
$ scripts/drive.sh oracle-one.sh fourmolu
$ python3 scripts/build-config.py $VERSUS tilia
$ python3 scripts/build-config.py $VERSUS fourmolu
$ python3 scripts/unsafe.py $VERSUS
$ python3 scripts/classify.py $VERSUS .
$ python3 scripts/timing.py $VERSUS
$ python3 scripts/repro.py $VERSUS tilia 10 1
$ python3 scripts/repro.py $VERSUS fourmolu 10 1
```

- `build-config.py` judges every module the oracle found changed again in
  the one configuration the real build sees (GHC 9.10.3, the versions of
  the plan Cabal made, the component's `cpp-options`), so that a change in
  a configuration no build of today takes is told apart.
- `unsafe.py` runs `fourmolu --unsafe` on the modules Fourmolu's own check
  rejected and judges what it would have written.
- `repro.py` reproduces a seeded sample of 10 modules of each failure
  category, and of each kind of comment defect, each in a one-module
  package of its own, or in a copy of its whole package where what it
  imports from its package decides the outcome.

## The results

- `attempted.tsv`: the set of modules, each with how it entered it.
- `results-tilia.json`, `results-fourmolu.json`: the summary of each
  formatter and the records of the modules that did not simply come out
  formatted, with the cause of each.
- `outcomes.tsv.gz`: the category of every module for both formatters.
- `timing.json`: the time each run took.
- `repro-tilia.json`, `repro-fourmolu.json`: the reproductions.

[tilia]: https://github.com/mrkkrp/tilia
[fourmolu]: https://hackage.haskell.org/package/fourmolu-0.21.0.0
