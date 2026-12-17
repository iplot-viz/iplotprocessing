# iplotProcessing

Data processing for IDV components (MINT, iplotlib, ...) that plot IMAS and CODAC data.

`iplotProcessing` provides:

- `BufferObject`: a numpy array with a `unit` attribute;
- `Signal`: a set of `BufferObject`s (time base and data, or other axes) on which arithmetic
  and numpy functions act on the data and keep the time base;
- `Parser`: evaluates user expressions such as `${ip} * 2 + np.max(${bt})`, where
  `${...}` stands for a signal, with numpy, scipy and user-chosen Python modules available;
- `align`: puts several signals on a common time base, so that they can be combined.

## Requirements

- Python >= 3.9 (CI runs on Python 3.11, on Linux and Windows)
- `iplotLogging >= 1.2.0`, `numpy >= 1.19.5`, `scipy >= 1.5.4`. The full list, with test
  dependencies, is in [pyproject.toml](pyproject.toml).

## Installation

From PyPI:

```bash
pip install iplotProcessing
```

From source, with test dependencies:

```bash
git clone https://github.com/iplot-viz/iplotprocessing.git
cd iplotprocessing
pip install -e ".[test]"
```

## Package layout

```
iplotProcessing/
├── common/          # exceptions, time units, interpolation kinds, grid alignment modes
├── core/            # BufferObject and Signal
├── math/
│   ├── expressions/     # the operators of Signal (binary, reflected, augmented, unary)
│   ├── pre_processing/  # grid_mixing: align signals on a common time base
│   └── compute/         # placeholders, empty for now
└── tools/           # Parser, hash_code, default_modules.json
```

## Quick start: signals

```python
from iplotProcessing.core import BufferObject, Signal

t = BufferObject([0.0, 1.0, 2.0, 3.0], unit="s")

a = Signal()
a.data_store[0] = t                                           # time
a.data_store[1] = BufferObject([1.0, 2.0, 3.0, 4.0], unit="A")  # data

b = Signal()
b.data_store[0] = t
b.data_store[1] = BufferObject([10.0, 20.0, 30.0, 40.0], unit="A")

c = a + b
print(c.time, c.data)   # [0. 1. 2. 3.] [11. 22. 33. 44.]
print(c.time.unit)      # s
```

- `signal.data_store` is the list of the underlying `BufferObject`s. **Set data through it**
  (`signal.data_store[1] = ...`); the names (`signal.time`, `signal.data`) are for reading.
- `signal.alias_map` maps the names to positions in `data_store`. The default is
  `{'time': {'idx': 0, 'independent': True}, 'data': {'idx': 1}}`. Independent entries are
  axes (time, `r`, `z`); the others are the values. For example, an envelope signal uses
  `time`, `dmin`, `dmax`, `davg`, and a contour uses `r`, `z`, `psi`.
- Operators (`+ - * / // % @ ** << >> & | ^`, their reflected and in-place forms, unary
  `-`, `abs`, `~`) and numpy ufuncs (`np.sqrt(signal)`, ...) apply to the dependent
  entries only; the axes are kept as they are. Both signals must have the same time base;
  use `align` (below) when they don't.
- The result of an operation on a `BufferObject` has its `unit` cleared (`''`): units are not
  converted or propagated.

## Expressions

`Parser` evaluates a Python expression in which `${name}` refers to a signal:

```python
from iplotProcessing.tools import Parser

p = Parser()
p.clear_expr()
p.set_expression("${ip} * ${bt} + np.max(${ip})")
p.substitute_var({"ip": ip_signal, "bt": bt_signal})
p.eval_expr()
print(p.result)        # a BufferObject
```

Steps:

1. `clear_expr()` resets the previous expression and its variables. Call it before each new
   expression.
2. `set_expression(expr, is_expression=False)` checks and compiles `expr`. A string with
   no `${` and `}` is taken as a plain variable name and not compiled (`p.is_valid` is
   `False`), unless `is_expression=True`.
3. `substitute_var(values)` gives the signal for each name used in `${...}`.
4. `eval_expr()` evaluates it; the value is in `p.result`. The methods return the parser,
   so they can be chained: `p.substitute_var(values).eval_expr()`.

Syntax:

- `${name}` alone means the data of the signal (`${name}.data`). `${name}.time`,
  `${name}.data`, `${name}.dmin`, `${name}.dmax` and `${name}.davg` select an entry
  explicitly.
- A number followed by a time unit becomes a `numpy.timedelta64`: `${t}.time + 2s`. Units:
  `Y M W D h m s ms us ns`.
- Names available: the modules of the configuration (by default `np` and scipy, see below),
  the members of `Signal` and `BufferObject`, and those added with `p.inject(dict)`.
  `Parser.get_var_expression(expr)` lists the names used in `${...}`.

Restrictions, to keep evaluation safe and fast. Expressions are rejected with
`InvalidExpression` (from `iplotProcessing.common`) when they:

- contain `**`, `for `, `if `, `__`, `[]`, `()` or `{}`. So calls without arguments, such as
  `${x}.max()`, are rejected: use `np.max(${x})`;
- use a name that isn't available (for example `os.getcwd`);
- have unbalanced `${` and `}`.

At evaluation, a `TypeError` (often a missing value in `substitute_var`) is raised as
`InvalidVariable`, which lists the names without a value.

`Parser` is a singleton: `Parser()` always returns the same instance, so the modules of the
configuration are imported only once per process.

## Combining signals on different time bases

```python
from iplotProcessing.math.pre_processing.grid_mixing import align
from iplotProcessing.common.grid_mixing import GridAlignmentMode
from iplotProcessing.common.interpolation import InterpolationKind

result = align([a, b], curr_signal=a,
               mode=GridAlignmentMode.UNION,        # or INTERSECTION
               kind=InterpolationKind.PREVIOUS)     # or LINEAR, NEAREST, CUBIC, ...
```

- All signals must have the same `alias_map`; otherwise `align` returns `None`. Each signal
  also needs a `label` and an `envelope` (`True` or `False`) attribute: a signal without
  them is skipped.
- `UNION` uses every time point of all signals; `INTERSECTION` uses evenly spaced points over
  the overlap of their time ranges. Values are interpolated with `scipy.interpolate.interp1d`
  of the given `kind`. With `PREVIOUS`, points before the first sample of a signal are `nan`.
- Multi-dimensional data is interpolated along each axis that follows an independent array:
  axis 0 follows the first, axis 1 the second, and so on. A profile (time with data of shape
  `(time, radius)`) is interpolated along time; a contour `psi(r, z)` along `r` and `z`.
- `curr_signal` is changed in place: its time base and data are replaced. The others are not.
- The return value is a dict `{label or 'self': {'time': ..., 'data': ...}}` with the
  aligned arrays. It can be passed to `Parser.substitute_var(values, dict_result)`, so that
  the expression uses the aligned values.

## Python modules in expressions

The modules available in expressions are listed in a JSON file, `default_modules.json`:

```json
{
    "modules": ["numpy as np", "scipy.*"],
    "user_modules": []
}
```

- `modules` are the default modules, shipped with the package.
- `user_modules` are added by the user (for example from the MINT GUI) and saved in the file.

Each entry is an import of a **module**:

| Entry                       | Names available in expressions                                   |
|-----------------------------|------------------------------------------------------------------|
| `numpy as np`               | `numpy`, `np`, and the members of numpy (`max`, `sqrt`, ...), of its submodules and their classes |
| `scipy.*`                   | `scipy`, and the members of scipy, of its submodules and their classes |
| `mytools`                   | `mytools`, and the members of `mytools` and of its submodules     |
| `from scipy import signal as sg` | `sg`, and the members of `scipy.signal` (not of its submodules) |

The `from ... import ...` form only imports modules, not functions: `from mytools import
double` fails if `double` is a function. A user module must be importable (on `sys.path`).

The file is read from the folder given by the `IPLOT_PMODULE_PATH` environment variable,
and by default from the folder of the installed package (`iplotProcessing/tools/`):

| Variable             | Default                        | Meaning                                       |
|----------------------|--------------------------------|-----------------------------------------------|
| `IPLOT_PMODULE_PATH` | folder of `iplotProcessing/tools` | Folder of `default_modules.json`.          |

> **Notes**
>
> - The variable is read when `iplotProcessing.tools` is imported: set it before.
> - When the installation is read-only (a shared environment), set `IPLOT_PMODULE_PATH` to a
>   folder of your own, so that user modules can be saved. Otherwise
>   `p.has_access_to_config()` is `False` and changes are not saved.
> - **Copy `default_modules.json` into that folder.** If the file is missing or not valid
>   JSON, a new one is written with no modules at all, not even numpy.
> - With an editable install (`pip install -e .`) and no `IPLOT_PMODULE_PATH`, user modules
>   are written into `iplotProcessing/tools/default_modules.json` of the repository: don't
>   commit that change.

Managing modules:

```python
p = Parser()
p.add_module_to_config("mytools")   # saves it in user_modules
p.load_modules("mytools")           # makes it available now
p.reload_module("mytools")          # imports the user modules again, after editing their files
p.get_modules()                     # ['numpy as np', 'scipy.*', 'mytools']
p.clear_modules([2])                # removes user modules by their index in get_modules()
p.reset_modules()                   # removes all user modules
```

When the parser is created, a module of the configuration that can't be imported is logged
and removed from the configuration.

## Other tools

- `iplotProcessing.tools.hash_code(obj, propnames)`: an MD5 hash of the given attributes of
  an object (in sorted order of their names); `hash_tuple(payload)` hashes a tuple.
- `iplotProcessing.common`: the exceptions `InvalidExpression`, `InvalidVariable`,
  `InvalidNDims`, and the lists of time units `DATE`, `TIME`, `PRECISE_TIME`, `DATE_TIME`,
  `DATE_TIME_PRECISE`.

The package version is available as `iplotProcessing.__version__`.

## Known limitations

- `math/compute/` (correlation, fft, interpolation, zero crossings) and
  `math/pre_processing/` binning, sampling and smoothing are empty placeholders.

## Running the tests

```bash
pip install -e ".[test]"
pytest --cov=iplotProcessing
```

`iplotLogging` writes its log file under `~/.local/1Dtool/logs` by default; set
`IPLOT_LOG_PATH` to write it elsewhere.

## Contributing

1. Fork the repository.
2. Create your feature branch: `git checkout -b my-new-feature`
3. Commit your changes: `git commit -am 'Add some feature'`
4. Push to the branch: `git push origin my-new-feature`
5. Open a pull request against `develop`.

## License

MIT
