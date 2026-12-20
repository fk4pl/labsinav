from sqlalchemy import func, select

from scripts.seed import CODE_EXAM_TITLE, DRAFT_EXAM_TITLE, seed, summary
from server.db.models import Exam, Question, SchoolClass, User
from server.db.session import get_session, reset_db


def test_seed_counts(seeded_db) -> None:
    with get_session() as session:
        assert summary(session) == {
            "kullanıcı": 31, "sınıf": 2, "kategori": 4, "soru": 23, "sınav": 2,
        }


def test_student_numbers_and_classes(seeded_db) -> None:
    with get_session() as session:
        students = session.scalars(
            select(User).where(User.role == "student").order_by(User.username)
        ).all()
        usernames = [s.username for s in students]
        assert usernames == [str(n) for n in range(260101001, 260101031)]
        class_names = [s.school_class.name for s in students]
        assert class_names[:15] == ["1. Öğretim A"] * 15
        assert class_names[15:] == ["1. Öğretim B"] * 15


def test_question_types_and_answers(seeded_db) -> None:
    with get_session() as session:
        questions = session.scalars(select(Question)).all()
        mcqs = [q for q in questions if q.type == "mcq"]
        classics = [q for q in questions if q.type == "classic"]
        assert len(mcqs) == 12 and len(classics) == 8
        for q in mcqs:
            assert len(q.options) == 4
            assert sum(o.is_correct for o in q.options) == 1
        # Doğru cevap her zaman aynı şıkta olmamalı
        assert len({next(o.order_index for o in q.options if o.is_correct) for q in mcqs}) > 1
        for q in classics:
            assert len(q.accepted_answers) >= 1


def test_draft_exam(seeded_db) -> None:
    with get_session() as session:
        exam = session.scalars(select(Exam).where(Exam.title == DRAFT_EXAM_TITLE)).one()
        assert exam.status == "draft"
        assert exam.duration_minutes == 20
        assert len(exam.exam_questions) == 10
        assert exam.school_class.name == "1. Öğretim A"
        assert exam.created_by is not None


def test_seed_is_repeatable(seeded_db) -> None:
    reset_db()
    with get_session() as session:
        seed(session)
    with get_session() as session:
        assert session.scalar(select(func.count()).select_from(User)) == 31
        assert session.scalar(select(func.count()).select_from(SchoolClass)) == 2


def test_seed_with_80_students_splits_classes_in_half(empty_db) -> None:
    with get_session() as session:
        seed(session, student_count=80)
    with get_session() as session:
        students = session.scalars(
            select(User).where(User.role == "student").order_by(User.username)
        ).all()
        assert [s.username for s in students] == [str(n) for n in range(260101001, 260101081)]
        class_names = [s.school_class.name for s in students]
        assert class_names[:40] == ["1. Öğretim A"] * 40
        assert class_names[40:] == ["1. Öğretim B"] * 40
        # İlk 30 isim listeden gelir; hepsinin adı ve soyadı vardır
        assert students[0].full_name == "Ahmet Yılmaz"
        assert all(len(s.full_name.split()) == 2 for s in students)


def test_seed_students_argument() -> None:
    from scripts.seed import parse_args

    assert parse_args([]).students == 30
    assert parse_args(["--students", "80"]).students == 80


def test_load_demo_data_resets_and_seeds(seeded_db) -> None:
    """Eğitmen uygulamasındaki "Örnek veri yükle" ile aynı fonksiyon."""
    from scripts.seed import load_demo_data
    from server.services.auth import authenticate

    with get_session() as session:  # sonradan eklenen veri silinmeli
        session.add(SchoolClass(name="Fazla sınıf"))
    counts = load_demo_data(student_count=4)
    assert counts == {"kullanıcı": 5, "sınıf": 2, "kategori": 4, "soru": 23, "sınav": 2}
    assert authenticate("egitmen", "egitmen123") is not None
    assert authenticate("260101001", "260101001") is not None


def test_code_questions_are_seeded(seeded_db) -> None:
    from server.db.models import Category
    from server.services import question_bank

    with get_session() as session:
        category = session.scalars(select(Category).where(Category.name == "Kod")).one()
        questions = session.scalars(
            select(Question).where(Question.type == "code").order_by(Question.id)
        ).all()
        assert len(questions) == 3 and all(q.category_id == category.id for q in questions)
        for question in questions:
            visible = [t for t in question.test_cases if not t.is_hidden]
            hidden = [t for t in question.test_cases if t.is_hidden]
            assert (len(visible), len(hidden)) == (2, 3)
            assert question.default_points == 20
            ids = question.id
            # Seed'deki her soru, eğitmenin kaydedebileceği geçerli bir soru olmalı
            assert question_bank.validate_draft(question_bank.get_question(ids).draft) == []
        s1, s2, s3 = questions
        assert [(c.expected_time_complexity, c.expected_space_complexity)
                for c in (q.code_question for q in questions)] == [("O(1)", "O(1)"), ("O(n)", "O(1)"), ("O(n)", "O(1)")]
        assert [c.input_generator for c in (q.code_question for q in questions)] == ["int_n", "array_n", "int_n"]
        # S3: n = 0 ve n = 1 var, gizli testlerden biri n = 10^8
        assert {t.input for t in s3.test_cases} >= {"0\n", "1\n", "100000000\n"}
        assert any(t.is_hidden and t.input == "100000000\n" for t in s3.test_cases)
        assert any(t.is_hidden and t.input == "300000000\n" for t in s1.test_cases)
        # S2 testleri küçük kalır (n <= 1000)
        assert all(int(t.input.split()[0]) <= 1000 for t in s2.test_cases)


def test_code_demo_exam(seeded_db) -> None:
    with get_session() as session:
        exam = session.scalars(select(Exam).where(Exam.title == CODE_EXAM_TITLE)).one()
        assert exam.status == "draft" and exam.duration_minutes == 30
        assert exam.school_class.name == "1. Öğretim A"
        assert (exam.weight_tests, exam.weight_complexity) == (0.7, 0.3)
        by_type = {}
        for eq in exam.exam_questions:
            by_type.setdefault(eq.question.type, []).append(eq.points)
        assert by_type == {"code": [20, 20, 20], "mcq": [10, 10, 10, 10]}
