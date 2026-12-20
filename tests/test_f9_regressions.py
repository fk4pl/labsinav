"""F9 denetiminde bulunan P0/P1 hatalarının gerçek regresyon testleri."""
import json
from pathlib import Path
from datetime import timedelta
import pytest
from sqlalchemy import select, func
from openpyxl import load_workbook
from tests.qt_utils import qapp, qt_wait_until as wait
from tests.test_ws_exam_flow import clock, exam_id, WsServer, open_client, login, recv, send
from tests.code_helpers import CORRECT, create_code_exam, submit_code, student_id, IP, T0, fake_analysis, SaveAnswerRequest, needs_gcc
from server.db.session import get_session, get_engine, write_session, configure, init_db
from server.db.models import Answer, Submission, Exam, EventLog, SchoolClass
from server.services import exam_session as es, students, results, grading, code_eval, import_export
from student_app.net.client import ServerClient
from student_app.main import StudentWindow
from shared import config
from scripts.seed import seed
from PySide6.QtWidgets import QLabel

A = "260101001"
B = "260101002"

def record(case,**data):
    print('OBS',case,json.dumps(data,ensure_ascii=False,default=str),flush=True)

def scalar(column):
    with get_session() as s:
        return s.scalar(select(column))

def server_at(clock,port=0):
    srv=WsServer(host='127.0.0.1',port=port,clock=clock,tick_interval=0.05)
    srv.start()
    return srv

@pytest.fixture(autouse=True)
def isolated(empty_db,tmp_path,temp_events_log,fresh_code_eval,fast_bcrypt):
    assert Path(get_engine().url.database)==tmp_path/'test.db'
    assert config.EVENTS_LOG_PATH.parent==tmp_path
    yield
    code_eval.shutdown()

def move():
    students.move_students([student_id(A)],scalar(func.max(SchoolClass.id)))

@pytest.mark.parametrize('case',['LS01','LS02','LS04','NX01','CTRL'])
def test_desktop(case,exam_id,tmp_path,clock,monkeypatch):
    app=qapp()
    server=server_at(clock)
    c=ServerClient()
    w=StudentWindow(c,kiosk=True,backup_dir=tmp_path,last_server_path=tmp_path/'last.json')
    v=w.exam_view
    ev=[]
    for name in ['logged_in','exam_started','save_confirmed','submit_confirmed','exam_ended','error_received']:
        getattr(c,name).connect(lambda *args,n=name:ev.append(n if n!='error_received' else str(args[0])))
    def jump(seconds):
        clock.advance(timedelta(seconds=seconds))
        c.clock.update(clock())
        v._on_countdown_tick()
    try:
        w._on_login_requested('127.0.0.1',server.port,A,A)
        wait(lambda:'logged_in' in ev)
        server.start_exam(exam_id)
        wait(lambda:'exam_started' in ev)
        q=[q for q in v.state.questions if q.type=='classic']
        edit=v._page_for(q[0].id).editor._edit
        edit.setPlainText("eski")
        v.flush_saves()
        wait(lambda:'save_confirmed' in ev)
        path=v.backup_path
        if case=='LS04':
            port=server.port
            server.stop()
            wait(lambda:not v._online)
            jump(1202)
            server=server_at(clock,port)
            wait(lambda:ev.count('logged_in')==2,timeout=12)
            wait(lambda:scalar(Submission.status)=='submitted')
            jump(60)
            record(case,events=ev,locked=w.is_exam_locked(),db=scalar(Submission.status),banner=v.banner.text())
            assert not w.is_exam_locked()
            return
        if case=='LS02': jump(1199)
        if case=='NX01':
            with pytest.raises(students.StudentAdminError):
                move()
            with pytest.raises(students.StudentAdminError):
                students.update_student(student_id(A), "12345", "Test Öğrenci")
        if case=='LS01':
            original_save = es.save_answer
            def fail(*a,**kw): raise OSError("test write error")
            monkeypatch.setattr(es,'save_answer',fail)
        edit.setPlainText("yeni")
        assert 'yeni' in path.read_text('utf8')
        if case=='LS02':
            jump(1)
            wait(lambda:'exam_ended' in ev or w.pages.currentWidget()==w.finished_page)
        elif case=='NX01':
            v.flush_saves()
            wait(lambda:len(ev)>3)
        else:
            if case=='CTRL': v._page_for(q[1].id).editor._edit.setPlainText('ikinci')
            monkeypatch.setattr(v,'_confirm_finish',lambda:True)
            v._on_finish_clicked()
            v._on_finish_clicked()
            wait(lambda:'submit_confirmed' in ev or ('INTERNAL' in ev and not v._submitting))
        if case=='LS02': wait(lambda:scalar(Submission.status)=='submitted')
        with get_session() as s:
            saved=s.scalar(select(Answer.text_answer).where(Answer.question_id==q[0].id))
            n=s.scalar(select(func.count(Answer.id)))
        status=scalar(Submission.status)
        record(case,events=ev,db=status,stored=saved,count=n,backup=path.exists(),finished=w.pages.currentWidget()==w.finished_page,success=any('kaydedildi' in l.text() for l in w.finished_page.findChildren(QLabel)))
        if case=='CTRL': assert n==2 and ev.count('submit_confirmed')==1 and saved=='yeni'
        elif case=='NX01':
            assert saved=='yeni' and status=='in_progress'
        else:
            assert saved=='yeni' or (path.exists() and (case=='LS02' or status!='submitted'))
        if case=='LS01':
            assert status=='in_progress' and not w.pages.currentWidget()==w.finished_page
            monkeypatch.setattr(es,'save_answer',original_save)
            v._on_finish_clicked()
            wait(lambda:'submit_confirmed' in ev)
            assert scalar(Submission.status)=='submitted' and scalar(Answer.text_answer)=='yeni'
            assert ev.count('submit_confirmed')==1
    finally:
        v.stop()
        w.kiosk=False
        c.close()
        w.hide()
        w.deleteLater()
        app.processEvents()
        server.stop()

def test_LS03(exam_id,clock):
    srv=server_at(clock)
    try:
        with open_client(srv) as ws:
            login(ws,A)
            move()
            srv.start_exam(exam_id)
            try: questions=recv(ws,timeout=2)['payload']['exam']['questions']
            except TimeoutError:
                assert scalar(func.count(Submission.id))==0
                return
            count=scalar(func.count(Submission.id))
            q=next(q for q in questions if q['type']=='classic')
            send(ws,'save_answer',dict(exam_id=exam_id,question_id=q['id'],text_answer='a'))
            record('LS03',questions=len(questions),papers=count,reply=recv(ws)['payload'].get('code'))
            assert not questions and count==0
    finally: srv.stop()

def test_LS08(seeded_db,clock):
    with get_session() as s: eid=s.scalar(select(Exam.id).where(Exam.duration_minutes==30))
    srv=server_at(clock)
    try:
        srv.start_exam(eid)
        with open_client(srv) as ws:
            login(ws,A)
            assert recv(ws)['type']=='exam_start'
    finally: srv.stop()
    clock.advance(timedelta(minutes=40))
    srv=server_at(clock)
    try:
        wait(lambda:scalar(Submission.status)=='submitted')
    finally: srv.stop()
    with get_session() as s:
        events=s.scalars(select(EventLog.at).where(EventLog.event=='auto_submitted')).all()
        at=s.scalar(select(Submission.submitted_at))
    logs=[e['at'] for e in map(json.loads,config.EVENTS_LOG_PATH.read_text('utf8').splitlines()) if e['event']=='auto_submitted']
    record('LS08',submitted=at,events=events,logs=logs)
    assert events==[at] and len(logs)==1

@needs_gcc
def test_LS05(seeded_db,monkeypatch):
    from evaluator import complexity
    ex=create_code_exam()
    spec=code_eval.load_spec(ex.code_id)
    calls=[]
    def analyze(*args,**kw):
        calls.append(1)
        return fake_analysis() if len(calls)==1 else fake_analysis(time='O(n)',time_fit=0)
    monkeypatch.setattr(complexity,'analyze',analyze)
    seen=[]
    for no in [A,B]:
        es.check_can_run_code(student_id(no),ex.exam_id,ex.code_id,T0)
        seen.append(code_eval.measure_executor.submit(code_eval.measure_for_student,spec,CORRECT).result().time_complexity)
    sid=submit_code(ex,A,CORRECT)
    grading.grade_submission(sid)
    record("LS05",seen=seen,calls=len(calls),score=scalar(Submission.total_score))
    assert len(calls)==1 and scalar(Submission.total_score)==20

def workbook(eid,path):
    import_export.export_results_xlsx(eid,path)
    return load_workbook(path)

@needs_gcc
def test_LS06(seeded_db,tmp_path,monkeypatch):
    ex=create_code_exam()
    eid=ex.exam_id
    es.save_answer(student_id(A),SaveAnswerRequest(exam_id=eid,question_id=ex.mcq_id,selected_option_id=ex.right_option),IP,T0)
    sid=submit_code(ex,A,CORRECT)
    with monkeypatch.context() as m:
        m.setattr("evaluator.compiler.find_gcc",lambda:None)
        grading.grade_submission(sid)
    s=results.exam_summary(eid)
    row=results.student_results(eid)[0]
    wb=workbook(eid,tmp_path/'x.xlsx')
    sheet=list(wb.worksheets[1].values)
    record('LS06',pending=sid in grading.ungraded_submission_ids(),graded=s.graded_count,avg=s.average,wrong=row.wrong,xlsx=sheet[1][2:7])
    grading.grade_submission(sid)
    record('recovery',score=scalar(Submission.total_score),pending=grading.ungraded_submission_ids())
    assert not s.graded_count and s.average is None and row.wrong==0

@needs_gcc
def test_LS07(seeded_db,tmp_path):
    with get_session() as s:
        e=s.scalar(select(Exam).where(Exam.duration_minutes==30))
        eid=e.id
        qid=sorted(e.exam_questions,key=lambda q:q.order_index)[1].question_id
    es.start_exam(eid,T0)
    for i,name in enumerate(['kadane_akis','kadane_dizi','kaba_kuvvet']):
        code=Path('scripts/demo_code/s2_'+name+'.c').read_text('utf8')
        uid=student_id(str(int(A)+i))
        es.save_answer(uid,SaveAnswerRequest(exam_id=eid,question_id=qid,code=code),IP,T0)
        grading.grade_submission(es.submit(uid,eid,IP,T0).submission_id)
    stat=next(x for x in results.code_question_stats(eid) if x.question_id==qid)
    rows=results.code_student_rows(eid,qid)
    wb=workbook(eid,tmp_path/'s2.xlsx')
    sheet=list(wb['Kod Özeti'].values)
    col=next((j for j,n in enumerate(sheet[0]) if n and 'Tam Puan' in str(n)),None)
    full=sum(r.points==20 for r in rows)
    record("LS07",sheet_names=wb.sheetnames,values=[(r.passed,r.total,r.time_complexity,r.space_complexity,r.points) for r in rows],correct=stat.correct,full=full,avg=stat.average_points,heading=sheet[0][col] if col else None,xlsx=sheet[2][col] if col else None)
    assert stat.correct==3 and (col is None or sheet[2][col]==full)

@pytest.mark.parametrize("limit",[10000,100000])
def test_NX04(limit):
    from student_app.ui.exam_widgets import TextEditor,CodeEditor
    app=qapp()
    e=TextEditor() if limit==10000 else CodeEditor('')
    field=e._edit
    field.setPlainText("x"*(limit-1))
    field.moveCursor(field.textCursor().MoveOperation.End)
    field.insertPlainText("Z")
    assert len(field.toPlainText())==limit
    field.moveCursor(field.textCursor().MoveOperation.Start)
    field.insertPlainText("y")
    record("NX04",limit=limit,last_kept=field.toPlainText().endswith('Z'),undo=field.document().isUndoAvailable())
    assert field.toPlainText().endswith("Z") and field.document().isUndoAvailable()
    assert len(field.toPlainText()) == limit
    field.undo()
    assert field.toPlainText() == "x" * (limit - 1)

@pytest.mark.parametrize('kind',['classic','mcq','code'])
@pytest.mark.parametrize('online',[True,False])
def test_finish(kind,online,exam_id,clock,tmp_path):
    app=qapp()
    if kind!='classic': exam_id=create_code_exam(start=False).exam_id
    srv=server_at(clock)
    c=ServerClient()
    w=StudentWindow(c,kiosk=True,backup_dir=tmp_path,last_server_path=tmp_path/'last.json')
    v=w.exam_view
    try:
        srv.start_exam(exam_id)
        w._on_login_requested('127.0.0.1',srv.port,A,A)
        wait(lambda:v.is_active)
        q=next(q for q in v.state.questions if q.type==kind)
        editor=v._page_for(q.id).editor
        def answer(i):
            if kind=='mcq':editor._group.buttons()[i].click()
            else:editor._edit.setPlainText(['eski','yeni'][i] if kind=='classic' else ['int main(){return 0;}',CORRECT][i])
        answer(0)
        v.flush_saves()
        wait(lambda:not v.state.dirty)
        if not online:
            srv.stop()
            wait(lambda:not v._online)
        path=v.backup_path
        clock.advance(timedelta(seconds=1199))
        c.clock.update(clock())
        answer(1)
        assert path.exists()
        clock.advance(timedelta(seconds=1 if online else 17))
        c.clock.update(clock())
        v._on_countdown_tick()
        if online:wait(lambda:scalar(Submission.status)=='submitted' and not w.is_exam_locked())
        else:es.finish_expired_exams(clock())
        with get_session() as s:
            a=s.scalar(select(Answer))
            has_new=dict(mcq=a.selected_option_id==q.options[-1].id if q.options else False,code=a.code==CORRECT,classic=a.text_answer=="yeni")[kind]
        record('boundary',kind=kind,online=online,status=scalar(Submission.status),locked=w.is_exam_locked(),new=has_new,backup=path.exists())
        assert not w.is_exam_locked() and (path.exists() or has_new)
    finally:
        v.stop()
        w.kiosk=False
        c.close()
        w.hide()
        w.deleteLater()
        app.processEvents()
        if online:srv.stop()

def test_NX02_servers(exam_id,clock,tmp_path,monkeypatch):
    app=qapp()
    d=tmp_path/'student'
    for i in range(2):
        if i:
            configure(tmp_path/'another.db')
            init_db()
            assert Path(get_engine().url.database)==tmp_path/'another.db'
            monkeypatch.setattr(config,'EVENTS_LOG_PATH',tmp_path/'second.log')
            with write_session() as s:
                seed(s)
                s.flush()
        srv=server_at(clock, port if i else 0)
        port=srv.port
        c=ServerClient()
        w=StudentWindow(c,kiosk=False,backup_dir=d,last_server_path=d/'last.json')
        v=w.exam_view
        try:
            srv.start_exam(exam_id)
            w._on_login_requested('127.0.0.1',srv.port,A,A)
            wait(lambda:v.is_active)
            if not i:
                q=next(q for q in v.state.questions if q.type=='classic')
                v._page_for(q.id).editor._edit.setPlainText('sentinel')
                assert 'sentinel' in v.backup_path.read_text('utf8')
            else:
                wait(lambda:not v.state.dirty)
                transferred=scalar(Answer.text_answer)=='sentinel'
                record('NX02-WS',second_db_received=transferred)
                assert not transferred
        finally:
            v.stop()
            c.close()
            w.hide()
            w.deleteLater()
            app.processEvents()
            srv.stop()

@needs_gcc
def test_NX05(seeded_db,monkeypatch):
    ex=create_code_exam()
    sid=submit_code(ex,A,CORRECT)
    grading.grade_submission(sid)
    old=scalar(Submission.total_score)
    monkeypatch.setattr("evaluator.compiler.find_gcc",lambda:None)
    with pytest.raises(grading.GradingError):
        grading.regrade_exam(ex.exam_id)
    row=results.code_student_rows(ex.exam_id,ex.code_id)[0]
    record("NX05",before=old,after=scalar(Submission.total_score),answer=row.points,tests=row.passed,avg=results.exam_summary(ex.exam_id).average,pending=grading.ungraded_submission_ids())
    assert old==scalar(Submission.total_score) or results.exam_summary(ex.exam_id).average is None

def test_NX08(exam_id,clock,tmp_path,monkeypatch):
    from student_app.local_backup import LocalBackup
    from shared.protocol import UserInfo
    from student_app.ui.exam_view import ExamView
    from student_app.net.server_clock import ServerClock
    app=qapp()
    es.start_exam(exam_id,T0)
    start=es.join_exam(exam_id,student_id(A),IP,T0)
    sc=ServerClock()
    sc.update(T0)
    v=ExamView(sc,tmp_path)
    v.load_exam(start,UserInfo(id=student_id(A),username=A,full_name='Demo',class_name='A'))
    v.set_connection_state("reconnecting")
    def error(*args,**kwargs):raise OSError('synthetic')
    monkeypatch.setattr(LocalBackup,'save',error)
    q=next(q for q in start.exam.questions if q.type=='classic')
    v._page_for(q.id).editor._edit.setPlainText('sentinel')
    sc.update(start.ends_at+timedelta(seconds=16))
    v._on_countdown_tick()
    saved='sentinel' in v.backup_path.read_text('utf8')
    record("NX08",stored=saved,label=v.top_bar.save_label.text(),banner=v.banner.text(),offline_end=v._expired_offline)
    v.stop()
    assert saved or 'duruyor' not in v.top_bar.save_label.text()


def test_NX06():
    from student_app.ui.exam_widgets import McqEditor
    from shared.protocol import QuestionForStudent, OptionForStudent
    qapp()
    question = QuestionForStudent(id=1, type="mcq", text="C", points=10, order_index=0,
        options=[OptionForStudent(id=1, text="a && b", order_index=0),
                 OptionForStudent(id=2, text="a & b", order_index=1)])
    editor = McqEditor(question)
    assert [button.text() for button in editor._group.buttons()] == ["A)  a &&&& b", "B)  a && b"]
    editor._group.button(2).click()
    assert editor.value().selected_option_id == 2


def test_NX02_legacy_and_same_database(seeded_db, exam_id, tmp_path):
    from student_app.local_backup import LocalBackup
    from shared.protocol import SavedAnswer
    es.start_exam(exam_id, T0)
    uid = student_id(A)
    _, identity, _, _ = es.join_exam_for_connection(exam_id, uid, A, IP, T0)
    legacy = LocalBackup(tmp_path, A, exam_id)
    legacy.save({1: SavedAnswer(text_answer="legacy", updated_at=T0)}, set())
    scoped = LocalBackup(tmp_path, A, exam_id, "exam:" + identity)
    assert scoped.load() is None and legacy.path.exists()
    scoped.save({1: SavedAnswer(text_answer="new", updated_at=T0)}, set())
    es.extend_exam(exam_id, 5, T0)
    get_engine().dispose()
    configure(seeded_db)
    _, same, _, _ = es.join_exam_for_connection(exam_id, uid, A, IP, T0)
    assert same == identity
    assert LocalBackup(tmp_path, A, exam_id, "exam:" + same).load().answers[1].text_answer == "new"
    assert legacy.path.exists()


def test_LS03_moved_student_gets_new_class_exam(seeded_db, exam_id, clock):
    srv = server_at(clock)
    try:
        with open_client(srv) as ws:
            login(ws, A)
            move()
            srv.start_exam(exam_id)
            with pytest.raises(TimeoutError):
                recv(ws, timeout=1)
            with write_session() as session:
                exam = Exam(title="B", class_id=scalar(func.max(SchoolClass.id)), duration_minutes=20)
                from server.db.models import ExamQuestion
                exam.exam_questions = [ExamQuestion(question_id=1, points=10, order_index=0)]
                session.add(exam)
                session.flush()
                new_id = exam.id
            srv.start_exam(new_id)
            assert recv(ws)["payload"]["exam"]["id"] == new_id
    finally:
        srv.stop()


def test_LS01_old_ack_does_not_submit_until_latest_answers(tmp_path, monkeypatch):
    """İlk onay gelmeden iki cevap değişirse teslim ancak son onaylardan sonra gider."""
    from student_app.demo import DemoBackend
    from shared.protocol import SaveOk

    qapp()
    backend = DemoBackend(30)
    window = StudentWindow(backend, backup_dir=tmp_path)
    backend.start()
    view = window.exam_view
    sent = []
    submits = []
    monkeypatch.setattr(backend, "request", lambda kind, request: (
        sent.append(request) if kind == "save_answer" else submits.append(request)
    ) or "test")
    first = view._pages[3].editor._edit
    first.setPlainText("eski")
    view.flush_saves()
    first.setPlainText("yeni")
    # Bir başka soru daha değişti; önce ilk cevabın onayı gelmeli.
    from shared.protocol import SavedAnswer
    other_id = view.state.questions[4].id
    view.state.set_answer(other_id, SavedAnswer(text_answer="ikinci"), backend.clock.now())
    monkeypatch.setattr(view, "_confirm_finish", lambda: True)
    view._on_finish_clicked()
    assert len(sent) == 1 and not submits
    view.on_save_ok(SaveOk(question_id=sent[0].question_id, saved_at=backend.clock.now()))
    assert len(sent) == 2 and sent[1].text_answer == "yeni" and not submits
    view.on_save_ok(SaveOk(question_id=sent[1].question_id, saved_at=backend.clock.now()))
    assert len(sent) == 3 and sent[2].question_id == other_id and not submits
    view.on_save_ok(SaveOk(question_id=other_id, saved_at=backend.clock.now()))
    assert len(submits) == 1
    view.stop()
    backend.close()


def test_LS03_renumbered_connection_requires_login(seeded_db, exam_id, clock):
    from websockets.exceptions import ConnectionClosed
    srv = server_at(clock)
    try:
        with open_client(srv) as ws:
            login(ws, A)
            students.update_student(student_id(A), "12345", "Yeni Öğrenci")
            srv.start_exam(exam_id)
            with pytest.raises(ConnectionClosed) as closed:
                recv(ws, timeout=3)
            assert closed.value.rcvd.code == 4002
            assert scalar(func.count(Submission.id)) == 0
        with open_client(srv) as ws:
            send(ws, "login", {"username": "12345", "password": A})
            assert recv(ws)["type"] == "login_ok"
            assert recv(ws)["type"] == "exam_start"
    finally:
        srv.stop()


def test_NX04_paste_replaces_selection_without_losing_undo():
    from PySide6.QtCore import QMimeData
    from PySide6.QtGui import QTextCursor
    from student_app.ui.exam_widgets import _LimitedTextEdit
    qapp()
    field = _LimitedTextEdit(5)
    field.setPlainText("12345")
    cursor = field.textCursor()
    cursor.setPosition(1)
    cursor.setPosition(3, QTextCursor.MoveMode.KeepAnchor)
    field.setTextCursor(cursor)
    too_long = QMimeData()
    too_long.setText("abc")
    field.insertFromMimeData(too_long)
    assert field.toPlainText() == "12345"
    exact = QMimeData()
    exact.setText("ab")
    field.insertFromMimeData(exact)
    assert field.toPlainText() == "1ab45"
    field.undo()
    assert field.toPlainText() == "12345"


def test_LS01_login_ok_precedes_concurrent_exam_start(seeded_db, exam_id, clock, monkeypatch):
    import asyncio
    import threading
    from server.services.event_log import Event

    srv = server_at(clock)
    entered = threading.Event()
    release = threading.Event()
    original_log = srv.log

    async def delayed_log(event, **fields):
        if event == Event.LOGIN:
            entered.set()
            await asyncio.to_thread(release.wait, 5)
        await original_log(event, **fields)

    monkeypatch.setattr(srv, "log", delayed_log)
    try:
        with open_client(srv) as ws:
            send(ws, "login", {"username": A, "password": A})
            assert entered.wait(3)
            srv.start_exam(exam_id)
            with pytest.raises(TimeoutError):
                recv(ws, timeout=0.5)
            release.set()
            assert recv(ws)["type"] == "login_ok"
            assert recv(ws)["type"] == "exam_start"
    finally:
        release.set()
        srv.stop()
