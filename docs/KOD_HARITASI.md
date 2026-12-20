# Kod haritası

- **Ctrl+Shift+F** (tüm projede ara): tablodaki "Arama" metnini yapıştırın; o özelliğin bütün yerleri listelenir. Sadece `ÖZELLİK:` yazarsanız hepsi çıkar.
- **Ctrl+T** (sembole git): fonksiyon veya sınıf adını yazın (ör. `grade_submission`), doğrudan tanımına gider.
- **F12** (tanıma git): kodda bir fonksiyon çağrısının üstündeyken basın; o fonksiyonun tanımı açılır.

Her etiket, fonksiyonun hemen üstünde tek satırlık bir yorumdur: `# ÖZELLİK: <ad> — <ne yaptığı>`.

| Özellik | Dosya | Fonksiyon | Arama (Ctrl+Shift+F) |
|---|---|---|---|
| Giriş ve rol kontrolü | `instructor_app/ui/login.py` | `LoginDialog` | `ÖZELLİK: Giriş ve rol kontrolü` |
| Giriş ve rol kontrolü | `server/net/ws_server.py` | `handle_login` | `ÖZELLİK: Giriş ve rol kontrolü` |
| Giriş ve rol kontrolü | `server/services/auth.py` | `authenticate` | `ÖZELLİK: Giriş ve rol kontrolü` |
| Şifre hashleme (bcrypt) | `server/services/auth.py` | `hash_password` | `ÖZELLİK: Şifre hashleme (bcrypt)` |
| Şifre hashleme (bcrypt) | `server/services/auth.py` | `verify_password` | `ÖZELLİK: Şifre hashleme (bcrypt)` |
| Sunucu keşfi (UDP) | `server/net/discovery.py` | `DiscoveryResponder` | `ÖZELLİK: Sunucu keşfi (UDP)` |
| Sunucu keşfi (UDP) | `server/net/discovery.py` | `discover_server` | `ÖZELLİK: Sunucu keşfi (UDP)` |
| Sunucu keşfi (UDP) | `student_app/main.py` | `DiscoveryThread` | `ÖZELLİK: Sunucu keşfi (UDP)` |
| Mesaj yönlendirme (HANDLERS) | `server/net/ws_server.py` | `WsServer._dispatch` | `ÖZELLİK: Mesaj yönlendirme (HANDLERS)` |
| Mesaj yönlendirme (HANDLERS) | `server/net/ws_server.py` | `HANDLERS` | `ÖZELLİK: Mesaj yönlendirme (HANDLERS)` |
| Mesaj yönlendirme (HANDLERS) | `shared/protocol.py` | `Envelope` | `ÖZELLİK: Mesaj yönlendirme (HANDLERS)` |
| Mesaj yönlendirme (HANDLERS) | `shared/protocol.py` | `decode` | `ÖZELLİK: Mesaj yönlendirme (HANDLERS)` |
| Oturum ve yeniden bağlanma | `server/net/ws_server.py` | `WsServer.register` | `ÖZELLİK: Oturum ve yeniden bağlanma` |
| Oturum ve yeniden bağlanma | `server/services/exam_session.py` | `find_active_exam_for_student` | `ÖZELLİK: Oturum ve yeniden bağlanma` |
| Oturum ve yeniden bağlanma | `student_app/net/client.py` | `ServerClient._schedule_reconnect` | `ÖZELLİK: Oturum ve yeniden bağlanma` |
| Soru bankası | `server/services/question_bank.py` | `create_question` | `ÖZELLİK: Soru bankası` |
| Soru bankası | `server/services/question_bank.py` | `update_question` | `ÖZELLİK: Soru bankası` |
| Soru bankası | `server/services/question_bank.py` | `delete_question` | `ÖZELLİK: Soru bankası` |
| Kategoriler | `server/services/question_bank.py` | `create_category` | `ÖZELLİK: Kategoriler` |
| Kategoriler | `server/services/question_bank.py` | `delete_category` | `ÖZELLİK: Kategoriler` |
| Sınav oluşturma | `server/services/exam_admin.py` | `validate_exam_draft` | `ÖZELLİK: Sınav oluşturma` |
| Sınav oluşturma | `server/services/exam_admin.py` | `create_exam` | `ÖZELLİK: Sınav oluşturma` |
| Sınav oluşturma | `server/services/exam_admin.py` | `pick_random_questions` | `ÖZELLİK: Sınav oluşturma` |
| Sınav başlatma ve dağıtma | `server/net/ws_server.py` | `WsServer._send_exam_start_to_class` | `ÖZELLİK: Sınav başlatma ve dağıtma` |
| Sınav başlatma ve dağıtma | `server/services/exam_session.py` | `start_exam` | `ÖZELLİK: Sınav başlatma ve dağıtma` |
| Sınav başlatma ve dağıtma | `server/services/exam_session.py` | `build_exam_start` | `ÖZELLİK: Sınav başlatma ve dağıtma` |
| Süre yönetimi (ends_at) | `server/net/ws_server.py` | `WsServer._exam_ticker` | `ÖZELLİK: Süre yönetimi (ends_at)` |
| Süre yönetimi (ends_at) | `server/services/exam_session.py` | `extend_exam` | `ÖZELLİK: Süre yönetimi (ends_at)` |
| Süre yönetimi (ends_at) | `server/services/exam_session.py` | `_is_time_up` | `ÖZELLİK: Süre yönetimi (ends_at)` |
| Otomatik gönderim | `server/services/exam_session.py` | `finish_expired_exams` | `ÖZELLİK: Otomatik gönderim` |
| Otomatik gönderim | `server/services/exam_session.py` | `_finish_exam` | `ÖZELLİK: Otomatik gönderim` |
| Cevap kaydetme | `server/net/ws_server.py` | `handle_save_answer` | `ÖZELLİK: Cevap kaydetme` |
| Cevap kaydetme | `server/services/exam_session.py` | `save_answer` | `ÖZELLİK: Cevap kaydetme` |
| Cevap kaydetme | `student_app/ui/exam_view.py` | `ExamView.flush_saves` | `ÖZELLİK: Cevap kaydetme` |
| Sınavı gönderme | `server/services/exam_session.py` | `submit` | `ÖZELLİK: Sınavı gönderme` |
| Yerel yedek | `student_app/exam_state.py` | `ExamState.merge_backup` | `ÖZELLİK: Yerel yedek` |
| Yerel yedek | `student_app/local_backup.py` | `LocalBackup` | `ÖZELLİK: Yerel yedek` |
| Cevap anahtarı gizliliği | `server/services/exam_session.py` | `_question_for_student` | `ÖZELLİK: Cevap anahtarı gizliliği` |
| Cevap anahtarı gizliliği | `shared/protocol.py` | `QuestionForStudent` | `ÖZELLİK: Cevap anahtarı gizliliği` |
| Puanlama | `server/services/grading.py` | `is_answer_correct` | `ÖZELLİK: Puanlama` |
| Puanlama | `server/services/grading.py` | `grade_submission` | `ÖZELLİK: Puanlama` |
| Puanlama | `server/services/grading.py` | `regrade_exam` | `ÖZELLİK: Puanlama` |
| Cevap normalleştirme | `server/services/grading.py` | `normalize_answer` | `ÖZELLİK: Cevap normalleştirme` |
| Elle puan | `server/services/grading.py` | `set_manual_points` | `ÖZELLİK: Elle puan` |
| Elle puan | `server/services/grading.py` | `clear_manual_points` | `ÖZELLİK: Elle puan` |
| C derleme | `evaluator/compiler.py` | `find_gcc` | `ÖZELLİK: C derleme` |
| C derleme | `evaluator/compiler.py` | `check_banned` | `ÖZELLİK: C derleme` |
| C derleme | `evaluator/compiler.py` | `compile_c` | `ÖZELLİK: C derleme` |
| Test çalıştırma | `evaluator/runner.py` | `outputs_match` | `ÖZELLİK: Test çalıştırma` |
| Test çalıştırma | `evaluator/runner.py` | `run_tests` | `ÖZELLİK: Test çalıştırma` |
| Test çalıştırma | `server/services/code_eval.py` | `run_for_student` | `ÖZELLİK: Test çalıştırma` |
| Zaman ve bellek sınırı | `evaluator/runner.py` | `RunLimits` | `ÖZELLİK: Zaman ve bellek sınırı` |
| Zaman ve bellek sınırı | `evaluator/runner.py` | `_run_posix` | `ÖZELLİK: Zaman ve bellek sınırı` |
| Zaman ve bellek sınırı | `evaluator/sandbox_win.py` | `create_job` | `ÖZELLİK: Zaman ve bellek sınırı` |
| Zaman karmaşıklığı | `evaluator/complexity.py` | `classify` | `ÖZELLİK: Zaman karmaşıklığı` |
| Zaman karmaşıklığı | `evaluator/complexity.py` | `measure` | `ÖZELLİK: Zaman karmaşıklığı` |
| Yer karmaşıklığı | `evaluator/complexity.py` | `_analyze_kind` | `ÖZELLİK: Yer karmaşıklığı` |
| Yer karmaşıklığı | `evaluator/complexity.py` | `analyze_measurements` | `ÖZELLİK: Yer karmaşıklığı` |
| Karmaşıklık puanı | `evaluator/complexity.py` | `fit_score` | `ÖZELLİK: Karmaşıklık puanı` |
| Karmaşıklık puanı | `evaluator/complexity.py` | `combine_fit` | `ÖZELLİK: Karmaşıklık puanı` |
| Karmaşıklık puanı | `server/services/code_eval.py` | `calculate_score` | `ÖZELLİK: Karmaşıklık puanı` |
| Kod raporu | `instructor_app/ui/code_report.py` | `CodeReportWidget` | `ÖZELLİK: Kod raporu` |
| Kod raporu | `server/services/results.py` | `code_report` | `ÖZELLİK: Kod raporu` |
| Sınıf bazlı rapor | `instructor_app/ui/code_report.py` | `CodeAnalysisTab` | `ÖZELLİK: Sınıf bazlı rapor` |
| Sınıf bazlı rapor | `server/services/results.py` | `exam_summary` | `ÖZELLİK: Sınıf bazlı rapor` |
| Sınıf bazlı rapor | `server/services/results.py` | `student_results` | `ÖZELLİK: Sınıf bazlı rapor` |
| Sınıf bazlı rapor | `server/services/results.py` | `code_question_stats` | `ÖZELLİK: Sınıf bazlı rapor` |
| Excel dışa aktarma | `server/services/import_export.py` | `export_results_xlsx` | `ÖZELLİK: Excel dışa aktarma` |
| Excel içe aktarma | `server/services/import_export.py` | `preview_student_import` | `ÖZELLİK: Excel içe aktarma` |
| Excel içe aktarma | `server/services/import_export.py` | `apply_student_import` | `ÖZELLİK: Excel içe aktarma` |
| Loglar | `instructor_app/ui/logs.py` | `LogsPage` | `ÖZELLİK: Loglar` |
| Loglar | `server/services/event_log.py` | `Event` | `ÖZELLİK: Loglar` |
| Loglar | `server/services/event_log.py` | `log_event` | `ÖZELLİK: Loglar` |
| Odak kaybı ve kiosk | `server/net/ws_server.py` | `handle_focus_lost` | `ÖZELLİK: Odak kaybı ve kiosk` |
| Odak kaybı ve kiosk | `student_app/main.py` | `StudentWindow._enter_kiosk` | `ÖZELLİK: Odak kaybı ve kiosk` |
| Odak kaybı ve kiosk | `student_app/main.py` | `StudentWindow._on_focus_lost` | `ÖZELLİK: Odak kaybı ve kiosk` |
| Veritabanı tabloları | `server/db/models.py` | `Base` | `ÖZELLİK: Veritabanı tabloları` |
| Veritabanı tabloları | `server/db/session.py` | `init_db` | `ÖZELLİK: Veritabanı tabloları` |
| Veritabanı tabloları | `server/db/session.py` | `write_session` | `ÖZELLİK: Veritabanı tabloları` |
| Eski veritabanına sütun ekleme (ADDED_COLUMNS) | `server/db/session.py` | `ADDED_COLUMNS` | `ÖZELLİK: Eski veritabanına sütun ekleme (ADDED_COLUMNS)` |
| Eski veritabanına sütun ekleme (ADDED_COLUMNS) | `server/db/session.py` | `_add_missing_columns` | `ÖZELLİK: Eski veritabanına sütun ekleme (ADDED_COLUMNS)` |
| Öğrenci kaydı ve kayıt kodu | `server/net/ws_server.py` | `WsServer.join_code_wait_sec` | `ÖZELLİK: Öğrenci kaydı ve kayıt kodu` |
| Öğrenci kaydı ve kayıt kodu | `server/net/ws_server.py` | `handle_register` | `ÖZELLİK: Öğrenci kaydı ve kayıt kodu` |
| Öğrenci kaydı ve kayıt kodu | `server/services/registration.py` | `generate_join_code` | `ÖZELLİK: Öğrenci kaydı ve kayıt kodu` |
| Öğrenci kaydı ve kayıt kodu | `server/services/registration.py` | `register_student` | `ÖZELLİK: Öğrenci kaydı ve kayıt kodu` |
| Öğrenci kaydı ve kayıt kodu | `student_app/ui/register_dialog.py` | `RegisterDialog` | `ÖZELLİK: Öğrenci kaydı ve kayıt kodu` |
| Şifre değiştirme | `server/net/ws_server.py` | `handle_change_password` | `ÖZELLİK: Şifre değiştirme` |
| Şifre değiştirme | `server/services/auth.py` | `change_password` | `ÖZELLİK: Şifre değiştirme` |
| Şifre değiştirme | `student_app/ui/password_dialog.py` | `ChangePasswordDialog` | `ÖZELLİK: Şifre değiştirme` |
| Eğitmen şifre kurtarma | `scripts/reset_instructor.py` | `main` | `ÖZELLİK: Eğitmen şifre kurtarma` |
| Eğitmen şifre kurtarma | `server/services/auth.py` | `reset_instructor_password` | `ÖZELLİK: Eğitmen şifre kurtarma` |
| Pasifleştirme | `instructor_app/ui/students.py` | `StudentsPage._toggle_active` | `ÖZELLİK: Pasifleştirme` |
| Pasifleştirme | `server/services/students.py` | `set_active` | `ÖZELLİK: Pasifleştirme` |
| Çıkış | `student_app/main.py` | `StudentWindow._logout` | `ÖZELLİK: Çıkış` |
| Çıkış | `student_app/net/client.py` | `ServerClient.logout` | `ÖZELLİK: Çıkış` |
| Sınavı yeniden açma | `instructor_app/ui/exam_builder.py` | `ExamBuilderPage._reopen` | `ÖZELLİK: Sınavı yeniden açma` |
| Sınavı yeniden açma | `server/net/ws_server.py` | `WsServer._reopen_exam` | `ÖZELLİK: Sınavı yeniden açma` |
| Sınavı yeniden açma | `server/services/exam_session.py` | `reopen_exam` | `ÖZELLİK: Sınavı yeniden açma` |
| Yedek ve geri yükleme | `instructor_app/ui/data_menu.py` | `DataMenu.restore` | `ÖZELLİK: Yedek ve geri yükleme` |
| Yedek ve geri yükleme | `server/services/backup.py` | `backup_database` | `ÖZELLİK: Yedek ve geri yükleme` |
| Yedek ve geri yükleme | `server/services/backup.py` | `validate_backup` | `ÖZELLİK: Yedek ve geri yükleme` |
| Yedek ve geri yükleme | `server/services/backup.py` | `restore_database` | `ÖZELLİK: Yedek ve geri yükleme` |
