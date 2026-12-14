Fix generic aliases that reorder or omit parameters, including callable and variadic aliases. For example, given
``type Swapped[Key, Value] = dict[Value, Key]``, the docs now show ``Swapped[str, int]`` as ``dict[int, str]``.
Omitted arguments use their :pep:`696` defaults.
