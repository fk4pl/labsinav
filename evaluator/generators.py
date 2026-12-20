"""Karmaşıklık ölçümü için girdi üreteçleri. (Sahibi: D — FİNAL)

Her üreteç bir boyut `n` alır ve öğrenci programının standart girdisine verilecek metni döner.
Hepsi `random.Random(n)` tohumuyla çalışır: aynı n her zaman aynı metni üretir. Böylece ölçümler
tekrarlanabilir olur ve öğrencinin gördüğü ölçüm ile puanlama ölçümü aynı girdiyle yapılır.

| Ad               | Üretilen girdi                                  |
|------------------|-------------------------------------------------|
| `int_n`          | `n`                                             |
| `array_n`        | `n`, ardından [-1000, 1000] aralığında n sayı   |
| `sorted_array_n` | aynısı, küçükten büyüğe sıralı                  |
| `string_n`       | `n`, ardından n uzunluğunda küçük harf metni    |
"""

import random
import string
from collections.abc import Callable

VALUE_RANGE = (-1000, 1000)   # array_n / sorted_array_n sayıları
MIN_N = 2                     # log n gibi hesaplar için en az 2 gerekir
# Üreteç başına en büyük n: yanlışlıkla çok büyük boyut girilirse eğitmen bilgisayarı donmasın.
MAX_N = {
    "int_n": 2_000_000_000,
    "array_n": 2_000_000,
    "sorted_array_n": 2_000_000,
    "string_n": 2_000_000,
}


def _int_n(n: int) -> str:
    return f"{n}\n"


def _random_numbers(n: int) -> list[int]:
    rng = random.Random(n)
    return [rng.randint(*VALUE_RANGE) for _ in range(n)]


def _array_text(n: int, numbers: list[int]) -> str:
    return f"{n}\n" + " ".join(map(str, numbers)) + "\n"


def _array_n(n: int) -> str:
    return _array_text(n, _random_numbers(n))


def _sorted_array_n(n: int) -> str:
    return _array_text(n, sorted(_random_numbers(n)))


def _string_n(n: int) -> str:
    rng = random.Random(n)
    return f"{n}\n" + "".join(rng.choices(string.ascii_lowercase, k=n)) + "\n"


_GENERATORS: dict[str, Callable[[int], str]] = {
    "int_n": _int_n,
    "array_n": _array_n,
    "sorted_array_n": _sorted_array_n,
    "string_n": _string_n,
}


def max_size(name: str) -> int:
    """Üretecin kabul ettiği en büyük n. Bilinmeyen ad → ValueError."""
    if name not in MAX_N:
        known = ", ".join(_GENERATORS)
        raise ValueError(f"Bilinmeyen girdi üreteci: '{name}'. Geçerli üreteçler: {known}.")
    return MAX_N[name]


def check_size(name: str, n: int) -> None:
    """Boyut MIN_N ile üretecin üst sınırı arasında değilse Türkçe ValueError fırlatır (F3 de bunu kullanır)."""
    largest = max_size(name)
    if n < MIN_N:
        raise ValueError(f"Girdi boyutu (n) en az {MIN_N} olmalı.")
    if n > largest:
        raise ValueError(f"'{name}' üreteci için girdi boyutu (n) en fazla {largest:,} olabilir.".replace(",", "."))


def generate(name: str, n: int) -> str:
    """`name` üretecinden n boyutlu girdi metnini üretir. Bilinmeyen ad veya sınır dışı n → ValueError."""
    check_size(name, n)
    return _GENERATORS[name](n)
