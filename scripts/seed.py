"""Örnek veri: python -m scripts.seed [--students N]

UYARI: Her çalıştırıldığında veri tabanındaki TÜM veriyi siler ve baştan oluşturur.

Giriş bilgileri:
    Eğitmen:   egitmen / egitmen123
    Öğrenciler: 260101001 … (varsayılan 30 öğrenci), şifre = öğrenci no
    İlk yarısı "1. Öğretim A", ikinci yarısı "1. Öğretim B" sınıfındadır.

Yük testi için: python -m scripts.seed --students 80  → A sınıfında 40 öğrenci.
"""

import argparse
import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from server.db.models import (
    Category,
    ClassicAcceptedAnswer,
    CodeQuestion,
    Exam,
    ExamQuestion,
    Question,
    QuestionOption,
    SchoolClass,
    TestCase,
    User,
)
from server.db.session import get_session, reset_db, write_session
from server.services.auth import hash_password
from shared import config

INSTRUCTOR = ("egitmen", "egitmen123", "Dr. Öğr. Üyesi Ayşe Korkmaz")
CLASS_A = "1. Öğretim A"
CLASS_B = "1. Öğretim B"
FIRST_STUDENT_NO = 260101001
STUDENT_NAMES = [
    "Ahmet Yılmaz", "Elif Kaya", "Mehmet Demir", "Zeynep Şahin", "Mustafa Çelik",
    "Ayşe Yıldız", "Emre Aydın", "Merve Öztürk", "Burak Arslan", "Selin Doğan",
    "Can Kılıç", "Büşra Aslan", "Oğuzhan Çetin", "İrem Koç", "Yusuf Kurt",
    "Ece Özdemir", "Furkan Şimşek", "Gizem Polat", "Kerem Erdoğan", "Dilara Güneş",
    "Hakan Aksoy", "Melike Uçar", "Serkan Tekin", "Nisa Karaca", "Barış Özkan",
    "Şeyma Yalçın", "Onur Bulut", "Gamze Acar", "İbrahim Avcı", "Tuğba Ünal",
]

CAT_ARRAYS = "Diziler"
CAT_POINTERS = "İşaretçiler"
CAT_LOOPS = "Döngüler ve Koşullar"

# (kategori, soru metni, [şıklar]) — okunması kolay olsun diye DOĞRU ŞIK HER ZAMAN İLK SIRADA yazılır;
# veri tabanına eklerken şıklar döndürülür, böylece doğru cevap hep "A" olmaz.
MCQ_QUESTIONS: list[tuple[str, str, list[str]]] = [
    (CAT_ARRAYS, "int a[5] = {1, 2, 3}; tanımından sonra a[4]'ün değeri nedir?",
     ["0", "3", "Belirsiz (çöp değer)", "Derleme hatası verir"]),
    (CAT_ARRAYS, "int dizi[10]; için sizeof(dizi) / sizeof(dizi[0]) ifadesinin değeri nedir?",
     ["10", "40", "4", "Platforma göre değişir"]),
    (CAT_ARRAYS, "C'de bir diziyi fonksiyona parametre olarak verdiğimizde fonksiyona ne aktarılır?",
     ["Dizinin ilk elemanının adresi", "Dizinin tamamının kopyası",
      "Dizinin eleman sayısı", "Dizinin son elemanı"]),
    (CAT_ARRAYS, "char s[] = \"Merhaba\"; için sizeof(s) kaçtır?",
     ["8", "7", "4", "1"]),
    (CAT_POINTERS, "int x = 5; int *p = &x; *p = 10; işlemlerinden sonra x kaçtır?",
     ["10", "5", "x'in adresi", "Tanımsız davranış"]),
    (CAT_POINTERS, "int a[] = {10, 20, 30}; int *p = a; ise *(p + 2) ifadesinin değeri nedir?",
     ["30", "12", "20", "a dizisinin adresi + 2"]),
    (CAT_POINTERS, "malloc ile ayrılan bellek işi bitince hangi fonksiyonla geri verilmelidir?",
     ["free", "delete", "release", "dealloc"]),
    (CAT_POINTERS, "Hiçbir geçerli adresi göstermeyen işaretçiye hangi değer atanması önerilir?",
     ["NULL", "0xFFFF", "-1", "void"]),
    (CAT_LOOPS, "for (int i = 0; i < 5; i++) printf(\"*\"); kaç tane * yazdırır?",
     ["5", "4", "6", "Sonsuz döngüye girer"]),
    (CAT_LOOPS, "Döngünün o anki adımını atlayıp bir sonraki adıma geçen anahtar kelime hangisidir?",
     ["continue", "break", "goto", "return"]),
    (CAT_LOOPS, "int x = 7; printf(\"%d\", x % 3); ifadesi ne yazdırır?",
     ["1", "2", "0", "2.33"]),
    (CAT_LOOPS, "Gövdesi en az bir kez çalışması garanti olan döngü hangisidir?",
     ["do-while", "while", "for", "Hiçbiri"]),
]

# (kategori, soru metni, [kabul edilen cevaplar])
CLASSIC_QUESTIONS: list[tuple[str, str, list[str]]] = [
    (CAT_ARRAYS, "C'de dizilerin ilk elemanının indisi kaçtır?", ["0", "sıfır"]),
    (CAT_ARRAYS, "C'de karakter dizilerinin (string) sonunu belirten özel karakterin adı nedir?",
     ["null karakter", "\\0", "null"]),
    (CAT_ARRAYS, "Bir string'in uzunluğunu (sonlandırıcı hariç) döndüren standart kütüphane fonksiyonu hangisidir?",
     ["strlen"]),
    (CAT_POINTERS, "Bir değişkenin bellek adresini almak için kullanılan operatör hangisidir?", ["&"]),
    (CAT_POINTERS, "İşaretçinin gösterdiği adresteki değere erişmek için kullanılan operatör hangisidir?",
     ["*"]),
    (CAT_POINTERS, "malloc, calloc ve free fonksiyonları hangi başlık dosyasında tanımlıdır?",
     ["stdlib.h", "<stdlib.h>"]),
    (CAT_LOOPS, "switch yapısında hiçbir case eşleşmediğinde çalışan bölümün anahtar kelimesi nedir?",
     ["default"]),
    (CAT_LOOPS, "int i = 0; while (i < 3) i++; döngüsü bittiğinde i'nin değeri kaçtır?", ["3", "üç"]),
]

CAT_CODE = "Kod"

# Demo kod soruları (docs/PROMPTLAR_FINAL.md H bölümü, scripts/demo_code/README.md).
# Beklenen çıktılar aşağıdaki küçük fonksiyonlarla hesaplanır (elle yazılmaz).
STARTER_CODE = "#include <stdio.h>\n\nint main(void) {\n    \n    return 0;\n}\n"


def _sum_to_n(n: int) -> int:
    return n * (n + 1) // 2


def _max_subarray(numbers: list[int]) -> int:
    """Tüm alt dizilere bakan kaba kuvvet (küçük girdiler için)."""
    return max(sum(numbers[i:j]) for i in range(len(numbers)) for j in range(i + 1, len(numbers) + 1))


def _fib_mod(n: int) -> int:
    a, b = 0, 1
    for _ in range(n):
        a, b = b, (a + b) % 1_000_000_007
    return a


def _array_input(numbers: list[int]) -> str:
    return f"{len(numbers)}\n" + " ".join(map(str, numbers)) + "\n"


S2_TESTS = [
    [-7], [-2, 1, -3, 4, -1, 2, 1, -5, 4],                 # görünür
    [-8, -3, -6, -2, -5], [0, 0, 0, 0], [-1000, 1000, 1000, -1000, 1000, -1000, 1000, 1000],  # gizli
]
S1_TESTS = [1, 10, 2, 65536, 300_000_000]                  # ilk 2 görünür
S3_TESTS = [0, 10, 1, 30, 100_000_000]                     # ilk 2 görünür

# (soru metni, üreteç, boyutlar, beklenen zaman, beklenen bellek, [(girdi, çıktı)])
CODE_QUESTIONS = [
    ("1'den n'e kadar olan tam sayıların toplamını bulan bir C programı yazın.\n"
     "Girdi: tek satırda n (1 ≤ n ≤ 300000000). Çıktı: toplam (long long).",
     "int_n", [1_000_000 * 2 ** i for i in range(9)], "O(1)", "O(1)",
     [(f"{n}\n", f"{_sum_to_n(n)}\n") for n in S1_TESTS]),
    ("n tam sayıdan oluşan bir dizinin en büyük toplamlı ardışık (boş olmayan) alt dizisinin toplamını bulun.\n"
     "Girdi: ilk satırda n, sonra n tam sayı. Çıktı: en büyük alt dizi toplamı.",
     "array_n", [125 * 2 ** i for i in range(14)], "O(n)", "O(1)",
     [(_array_input(t), f"{_max_subarray(t)}\n") for t in S2_TESTS]),
    ("n. Fibonacci sayısını 1000000007'ye bölümünden kalanı olarak bulun (F0 = 0, F1 = 1).\n"
     "Girdi: tek satırda n (0 ≤ n ≤ 100000000). Çıktı: F(n) mod 1000000007.",
     "int_n", list(range(20, 41, 2)), "O(n)", "O(1)",
     [(f"{n}\n", f"{_fib_mod(n)}\n") for n in S3_TESTS]),
]
CODE_POINTS = 20
CODE_EXAM_TITLE = "Final Demo — Kod Sınavı"
CODE_EXAM_MCQ_COUNT = 4
CODE_EXAM_MCQ_POINTS = 10

DEFAULT_STUDENT_COUNT = len(STUDENT_NAMES)

DRAFT_EXAM_TITLE = "C Programlama — Ara Sınav Denemesi"
DRAFT_EXAM_MCQ_COUNT = 6
DRAFT_EXAM_CLASSIC_COUNT = 4


def _student_no(index: int) -> str:
    return str(FIRST_STUDENT_NO + index)


def _student_name(index: int) -> str:
    """İlk 30 öğrenci listedeki isimleri alır; fazlası için ad ve soyadlar karıştırılır."""
    if index < len(STUDENT_NAMES):
        return STUDENT_NAMES[index]
    count = len(STUDENT_NAMES)
    first_name = STUDENT_NAMES[index % count].split()[0]
    last_name = STUDENT_NAMES[(index * 7 + index // count) % count].split()[-1]
    return f"{first_name} {last_name}"


def password_hashes(student_count: int) -> dict[str, str]:
    """Kullanıcı adı → şifre hash'i (eğitmen + öğrenciler).

    bcrypt bilerek yavaştır (30 öğrenci ≈ birkaç saniye). Hash'leri önceden hesaplamak,
    veri tabanı yazma kilidini bu süre boyunca tutmamızı önler.
    """
    hashes = {INSTRUCTOR[0]: hash_password(INSTRUCTOR[1])}
    for i in range(student_count):
        number = _student_no(i)
        hashes[number] = hash_password(number)  # öğrenci şifresi = öğrenci no
    return hashes


def _create_users(
    session: Session, student_count: int, hashes: dict[str, str],
) -> tuple[User, SchoolClass]:
    class_a = SchoolClass(name=CLASS_A)
    class_b = SchoolClass(name=CLASS_B)
    session.add_all([class_a, class_b])

    username, _password, full_name = INSTRUCTOR
    instructor = User(
        username=username, full_name=full_name,
        password_hash=hashes[username], role="instructor",
    )
    session.add(instructor)

    half = student_count // 2
    for i in range(student_count):
        number = _student_no(i)
        session.add(User(
            username=number, full_name=_student_name(i), password_hash=hashes[number],
            role="student", school_class=class_a if i < half else class_b,
        ))
    return instructor, class_a


def _create_questions(session: Session) -> tuple[list[Question], list[Question]]:
    categories = {name: Category(name=name) for name in (CAT_ARRAYS, CAT_POINTERS, CAT_LOOPS)}
    session.add_all(categories.values())

    mcqs = []
    for n, (cat, text, options) in enumerate(MCQ_QUESTIONS):
        question = Question(type="mcq", text=text, category=categories[cat], default_points=10)
        correct_text = options[0]
        shift = n % len(options)
        rotated = options[-shift:] + options[:-shift] if shift else options
        question.options = [
            QuestionOption(text=opt, is_correct=(opt == correct_text), order_index=i)
            for i, opt in enumerate(rotated)
        ]
        mcqs.append(question)

    classics = []
    for cat, text, answers in CLASSIC_QUESTIONS:
        question = Question(type="classic", text=text, category=categories[cat], default_points=10)
        question.accepted_answers = [ClassicAcceptedAnswer(answer=a) for a in answers]
        classics.append(question)

    session.add_all(mcqs + classics)
    return mcqs, classics


def _create_code_questions(session: Session) -> list[Question]:
    category = Category(name=CAT_CODE)
    session.add(category)
    questions = []
    for text, generator, sizes, time_cx, space_cx, tests in CODE_QUESTIONS:
        question = Question(type="code", text=text, category=category, default_points=CODE_POINTS)
        question.code_question = CodeQuestion(
            starter_code=STARTER_CODE, expected_time_complexity=time_cx,
            expected_space_complexity=space_cx, input_generator=generator,
            sizes_json=json.dumps(sizes), time_limit_ms=config.DEFAULT_TIME_LIMIT_MS,
            memory_limit_mb=config.DEFAULT_MEMORY_LIMIT_MB,
        )
        question.test_cases = [
            TestCase(input=inp, expected_output=out, is_hidden=i >= 2, order_index=i)
            for i, (inp, out) in enumerate(tests)
        ]
        questions.append(question)
    session.add_all(questions)
    return questions


def _create_code_exam(
    session: Session, instructor: User, school_class: SchoolClass,
    code_questions: list[Question], mcqs: list[Question],
) -> None:
    session.flush()
    exam = Exam(
        title=CODE_EXAM_TITLE, school_class=school_class, duration_minutes=30, status="draft",
        weight_tests=0.7, weight_complexity=0.3, created_by=instructor.id,
    )
    session.add(exam)
    items = [(q, CODE_POINTS) for q in code_questions]
    items += [(q, CODE_EXAM_MCQ_POINTS) for q in mcqs[:CODE_EXAM_MCQ_COUNT]]
    exam.exam_questions = [
        ExamQuestion(question_id=q.id, points=points, order_index=i)
        for i, (q, points) in enumerate(items)
    ]


def _create_draft_exam(
    session: Session, instructor: User, school_class: SchoolClass,
    mcqs: list[Question], classics: list[Question],
) -> None:
    session.flush()  # instructor.id ve soru id'leri oluşsun
    exam = Exam(
        title=DRAFT_EXAM_TITLE, school_class=school_class, duration_minutes=20,
        status="draft", created_by=instructor.id,
    )
    session.add(exam)
    chosen = mcqs[:DRAFT_EXAM_MCQ_COUNT] + classics[:DRAFT_EXAM_CLASSIC_COUNT]
    exam.exam_questions = [
        ExamQuestion(question_id=q.id, points=q.default_points, order_index=i)
        for i, q in enumerate(chosen)
    ]


def seed(
    session: Session, student_count: int = DEFAULT_STUDENT_COUNT,
    hashes: dict[str, str] | None = None,
) -> None:
    """Örnek veriyi verilen oturuma ekler (tablolar boş olmalı).

    student_count: toplam öğrenci sayısı; ilk yarısı A, ikinci yarısı B sınıfına girer.
    hashes: password_hashes() sonucu; verilmezse burada hesaplanır.
    """
    if hashes is None:
        hashes = password_hashes(student_count)
    instructor, class_a = _create_users(session, student_count, hashes)
    mcqs, classics = _create_questions(session)
    _create_draft_exam(session, instructor, class_a, mcqs, classics)
    code_questions = _create_code_questions(session)
    _create_code_exam(session, instructor, class_a, code_questions, mcqs)


def load_demo_data(student_count: int = DEFAULT_STUDENT_COUNT) -> dict[str, int]:
    """Veri tabanını SIFIRLAR ve örnek veriyi yükler; kayıt sayılarını döner.

    Komut satırı (python -m scripts.seed) ve eğitmen uygulamasındaki
    "Ayarlar → Örnek veri yükle (deneme)" bu fonksiyonu kullanır.
    """
    hashes = password_hashes(student_count)  # yavaş kısım: kilit dışında
    with write_session() as session:
        reset_db()
        seed(session, student_count, hashes)
    with get_session() as session:
        return summary(session)


def summary(session: Session) -> dict[str, int]:
    """Tablolardaki kayıt sayıları (ekrana yazdırmak ve test için)."""
    def count(model) -> int:
        return session.scalar(select(func.count()).select_from(model)) or 0

    return {
        "kullanıcı": count(User),
        "sınıf": count(SchoolClass),
        "kategori": count(Category),
        "soru": count(Question),
        "sınav": count(Exam),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Örnek veri oluşturur (veri tabanını SIFIRLAR).")
    parser.add_argument(
        "--students", type=int, default=DEFAULT_STUDENT_COUNT,
        help="toplam öğrenci sayısı, yarısı A yarısı B sınıfına (varsayılan: %(default)s)",
    )
    args = parser.parse_args(argv)
    if not 2 <= args.students <= 999:
        parser.error("--students 2 ile 999 arasında olmalı.")
    return args


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    config.ensure_runtime_dirs()
    print(f"Veri tabanı sıfırlanıyor: {config.DB_PATH}")
    print(f"{args.students} öğrenci oluşturuluyor (şifreler hash'lendiği için biraz sürebilir)…")
    counts = load_demo_data(args.students)
    print("Örnek veri oluşturuldu: " + ", ".join(f"{v} {k}" for k, v in counts.items()))
    print(f"Eğitmen girişi: {INSTRUCTOR[0]} / {INSTRUCTOR[1]}")
    half = args.students // 2
    print(f"{CLASS_A}: {_student_no(0)} … {_student_no(half - 1)}")
    print(f"{CLASS_B}: {_student_no(half)} … {_student_no(args.students - 1)}")
    print("Öğrenci şifresi = öğrenci no")


if __name__ == "__main__":
    main()
