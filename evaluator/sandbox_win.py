"""Windows'ta öğrenci programını Job Object içinde çalıştırma. (Sahibi: D — FİNAL)

Job Object, Windows'un bir grup süreci birlikte yönetmek için sunduğu "kap"tır. Bize üç şey sağlar:
  1. Sınır koyma: süreç en fazla N MB bellek kullanabilir, alt süreç (ör. system("...")) açamaz.
  2. Ölçme: job içindeki sürecin tepe belleğini Windows kendisi tutar.
  3. Temizlik: job kapatılınca içindeki süreçler de ölür (KILL_ON_JOB_CLOSE); program arkada kalmaz.

Süreç önce "askıda" (CREATE_SUSPENDED) başlatılır, job'a atanır, sonra devam ettirilir. Böylece program
tek satır bile çalışmadan sınırların içine girmiş olur.

Yeni bağımlılık yok: Windows API'si Python'un kendi ctypes modülüyle çağrılır.
Ayrıntılar: docs/PROMPTLAR_FINAL.md K5, ölçüm denemesi: docs/OLCUM_NOTLARI.md.
"""

import ctypes
import subprocess
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

# --- Windows sabitleri (winnt.h) ---
CREATE_SUSPENDED = 0x00000004
# Konsolsuz başlat: girdi/çıktı zaten borudan akıyor. Gizli konsol (CREATE_NO_WINDOW) açılışı ~20 ms
# yavaşlatıyordu (docs/OLCUM_NOTLARI.md, bölüm 3).
DETACHED_PROCESS = 0x00000008

JOB_INFO_ASSOCIATE_COMPLETION_PORT = 7   # JobObjectAssociateCompletionPortInformation
JOB_INFO_EXTENDED_LIMIT = 9              # JobObjectExtendedLimitInformation

LIMIT_ACTIVE_PROCESS = 0x00000008              # job'daki süreç sayısı sınırı
LIMIT_PROCESS_MEMORY = 0x00000100              # süreç başına bellek sınırı
LIMIT_DIE_ON_UNHANDLED_EXCEPTION = 0x00000400  # çökünce "çalışmayı durdurdu" penceresi açılmasın
LIMIT_KILL_ON_JOB_CLOSE = 0x00002000           # job kapanınca içindeki süreçler ölsün

MSG_PROCESS_MEMORY_LIMIT = 9  # completion port mesajı: süreç bellek sınırına çarptı

PROCESS_TERMINATE = 0x0001
PROCESS_SET_QUOTA = 0x0100
PROCESS_SUSPEND_RESUME = 0x0800
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_RIGHTS = (PROCESS_TERMINATE | PROCESS_SET_QUOTA
                  | PROCESS_SUSPEND_RESUME | PROCESS_QUERY_LIMITED_INFORMATION)

KILLED_EXIT_CODE = 0xDEAD  # job'u biz sonlandırınca sürecin çıkış kodu


# --- Windows yapıları (winnt.h); alan sırası ve tipleri birebir aynı olmalı ---
class _IoCounters(ctypes.Structure):
    _fields_ = [(name, ctypes.c_ulonglong) for name in (
        "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
        "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]


class _BasicLimitInformation(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_longlong),
        ("PerJobUserTimeLimit", ctypes.c_longlong),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimitInformation(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimitInformation),
        ("IoInfo", _IoCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _AssociateCompletionPort(ctypes.Structure):
    _fields_ = [("CompletionKey", ctypes.c_void_p), ("CompletionPort", wintypes.HANDLE)]


def _load_api() -> tuple[ctypes.WinDLL, ctypes.WinDLL]:
    """kernel32 ve ntdll fonksiyonlarının parametre tiplerini tanımlar (64 bit tutamaçlar kesilmesin)."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    ntdll = ctypes.WinDLL("ntdll")
    handle, dword, bool_ = wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL
    signatures = {
        "CreateJobObjectW": ([ctypes.c_void_p, wintypes.LPCWSTR], handle),
        "SetInformationJobObject": ([handle, ctypes.c_int, ctypes.c_void_p, dword], bool_),
        "QueryInformationJobObject": ([handle, ctypes.c_int, ctypes.c_void_p, dword,
                                       ctypes.c_void_p], bool_),
        "AssignProcessToJobObject": ([handle, handle], bool_),
        "TerminateJobObject": ([handle, ctypes.c_uint], bool_),
        "CreateIoCompletionPort": ([handle, handle, ctypes.c_size_t, dword], handle),
        "GetQueuedCompletionStatus": ([handle, ctypes.POINTER(dword),
                                       ctypes.POINTER(ctypes.c_size_t),
                                       ctypes.POINTER(ctypes.c_void_p), dword], bool_),
        "OpenProcess": ([dword, bool_, dword], handle),
        "GetProcessTimes": ([handle] + [ctypes.POINTER(ctypes.c_ulonglong)] * 4, bool_),
        "CloseHandle": ([handle], bool_),
    }
    for name, (argtypes, restype) in signatures.items():
        func = getattr(k32, name)
        func.argtypes, func.restype = argtypes, restype
    ntdll.NtResumeProcess.argtypes, ntdll.NtResumeProcess.restype = [handle], ctypes.c_long
    return k32, ntdll


_k32, _ntdll = _load_api()
INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value


class SandboxError(RuntimeError):
    """Job Object kurulamadı (Windows API hatası)."""


def _check(ok: object, what: str) -> None:
    """Windows API çağrısı başarısızsa hata kodunu içeren bir istisna fırlatır."""
    if not ok:
        raise SandboxError(f"{what} başarısız (Windows hata kodu {ctypes.get_last_error()})")


@dataclass
class Job:
    """Bir öğrenci programının kabı: job tutamacı ve bellek-sınırı mesajlarının geldiği port."""
    handle: int
    port: int


# ÖZELLİK: Zaman ve bellek sınırı — Windows'ta bellek sınırlı Job Object oluşturur.
def create_job(memory_limit_mb: int) -> Job:
    """Sınırları ayarlanmış yeni bir job oluşturur: bellek sınırı, tek süreç, kapanınca öldür."""
    handle = _k32.CreateJobObjectW(None, None)
    _check(handle, "CreateJobObject")
    try:
        _set_limits(handle, memory_limit_mb)
        port = _attach_completion_port(handle)
    except SandboxError:
        _k32.CloseHandle(handle)
        raise
    return Job(handle=handle, port=port)


def _set_limits(job_handle: int, memory_limit_mb: int) -> None:
    """Job'a sınırları yazar. ActiveProcessLimit=1: program alt süreç (cmd.exe vb.) açamaz."""
    info = _ExtendedLimitInformation()
    info.BasicLimitInformation.LimitFlags = (LIMIT_PROCESS_MEMORY | LIMIT_ACTIVE_PROCESS
                                             | LIMIT_DIE_ON_UNHANDLED_EXCEPTION
                                             | LIMIT_KILL_ON_JOB_CLOSE)
    info.BasicLimitInformation.ActiveProcessLimit = 1
    info.ProcessMemoryLimit = memory_limit_mb * 1024 * 1024
    ok = _k32.SetInformationJobObject(job_handle, JOB_INFO_EXTENDED_LIMIT,
                                      ctypes.byref(info), ctypes.sizeof(info))
    _check(ok, "SetInformationJobObject")


def _attach_completion_port(job_handle: int) -> int:
    """Job'a bir mesaj kutusu (I/O completion port) bağlar.

    Program bellek sınırına çarptığında Windows buraya "bellek sınırı" mesajı bırakır. Bu gerekli, çünkü
    malloc(1 GB) hemen NULL dönerse tepe bellek küçük kalır ve sadece tepe belleğe bakarak anlaşılamaz.
    """
    port = _k32.CreateIoCompletionPort(INVALID_HANDLE_VALUE, None, 0, 1)
    _check(port, "CreateIoCompletionPort")
    info = _AssociateCompletionPort(CompletionKey=None, CompletionPort=port)
    ok = _k32.SetInformationJobObject(job_handle, JOB_INFO_ASSOCIATE_COMPLETION_PORT,
                                      ctypes.byref(info), ctypes.sizeof(info))
    if not ok:
        _k32.CloseHandle(port)
    _check(ok, "Completion port bağlama")
    return port


def start_in_job(job: Job, exe_path: Path) -> tuple[subprocess.Popen, int]:
    """Programı askıda başlatır, job'a atar ve devam ettirir. (Popen, süreç tutamacı) döner.

    stdin/stdout boru (pipe) olarak açılır; çağıran taraf girdiyi yazar ve çıktıyı okur.
    """
    proc = subprocess.Popen(
        [str(exe_path)], cwd=str(exe_path.parent),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=CREATE_SUSPENDED | DETACHED_PROCESS,
    )
    process_handle = _k32.OpenProcess(PROCESS_RIGHTS, False, proc.pid)
    try:
        _check(process_handle, "OpenProcess")
        _check(_k32.AssignProcessToJobObject(job.handle, process_handle), "AssignProcessToJobObject")
        status = _ntdll.NtResumeProcess(process_handle)
        if status != 0:
            raise SandboxError(f"NtResumeProcess başarısız (durum {status & 0xFFFFFFFF:#x})")
    except SandboxError:
        proc.kill()   # askıdaki süreç arkada kalmasın
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass      # asıl hata (SandboxError) yine de aşağıda yukarı iletilir
        if process_handle:
            _k32.CloseHandle(process_handle)
        raise
    return proc, process_handle


def cpu_time_ms(process_handle: int) -> float:
    """Sürecin harcadığı CPU zamanı (kullanıcı + çekirdek), milisaniye.

    Dikkat: Windows bu değeri 15,6 ms'lik adımlarla tutar; bu yüzden süre ölçümünde duvar saati
    kullanılır, bu değer sadece bilgi olarak saklanır (docs/OLCUM_NOTLARI.md, bölüm 2).
    """
    creation, exit_, kernel, user = (ctypes.c_ulonglong() for _ in range(4))
    ok = _k32.GetProcessTimes(process_handle, ctypes.byref(creation), ctypes.byref(exit_),
                              ctypes.byref(kernel), ctypes.byref(user))
    _check(ok, "GetProcessTimes")
    return (kernel.value + user.value) / 10_000   # birim 100 ns → ms


def peak_memory_kb(job: Job) -> int:
    """Job içindeki sürecin ulaştığı en yüksek bellek (commit edilmiş özel bellek), KB."""
    info = _ExtendedLimitInformation()
    ok = _k32.QueryInformationJobObject(job.handle, JOB_INFO_EXTENDED_LIMIT,
                                        ctypes.byref(info), ctypes.sizeof(info), None)
    _check(ok, "QueryInformationJobObject")
    return info.PeakProcessMemoryUsed // 1024


def memory_limit_hit(job: Job) -> bool:
    """Mesaj kutusunda "bellek sınırına çarptı" mesajı var mı? (Kutuyu boşaltır, beklemez.)"""
    message, key, overlapped = wintypes.DWORD(), ctypes.c_size_t(), ctypes.c_void_p()
    hit = False
    while _k32.GetQueuedCompletionStatus(job.port, ctypes.byref(message), ctypes.byref(key),
                                         ctypes.byref(overlapped), 0):
        if message.value == MSG_PROCESS_MEMORY_LIMIT:
            hit = True
    return hit


def terminate(job: Job) -> None:
    """Job içindeki tüm süreçleri hemen öldürür (süre aşımı, çıktı sınırı, iptal)."""
    _k32.TerminateJobObject(job.handle, KILLED_EXIT_CODE)


def close(job: Job, process_handle: int | None = None) -> None:
    """Tutamaçları kapatır. KILL_ON_JOB_CLOSE sayesinde süreç hâlâ yaşıyorsa burada ölür."""
    if process_handle:
        _k32.CloseHandle(process_handle)
    _k32.CloseHandle(job.port)
    _k32.CloseHandle(job.handle)
