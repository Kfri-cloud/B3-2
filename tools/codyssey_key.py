"""Windows Credential Manager storage for the Codyssey endpoint only."""
import ctypes as ct
from ctypes import wintypes as wt
import os

TARGET = 'B3-2/copa.codyssey.kr'
GENERIC = 1
LOCAL_MACHINE = 2
NOT_FOUND = 1168


class Credential(ct.Structure):
    _fields_ = [
        ('Flags', wt.DWORD), ('Type', wt.DWORD), ('TargetName', wt.LPWSTR),
        ('Comment', wt.LPWSTR), ('LastWritten', wt.FILETIME),
        ('CredentialBlobSize', wt.DWORD), ('CredentialBlob', ct.c_void_p),
        ('Persist', wt.DWORD), ('AttributeCount', wt.DWORD), ('Attributes', ct.c_void_p),
        ('TargetAlias', wt.LPWSTR), ('UserName', wt.LPWSTR),
    ]


def _vault():
    if os.name != 'nt':
        raise OSError('Windows required')
    dll = ct.WinDLL('Advapi32.dll', use_last_error=True)
    pointer = ct.POINTER(Credential)
    dll.CredReadW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ct.POINTER(pointer)]
    dll.CredWriteW.argtypes = [pointer, wt.DWORD]
    dll.CredDeleteW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD]
    dll.CredFree.argtypes = [ct.c_void_p]
    dll.CredFree.restype = None
    return dll


def load():
    if os.name != 'nt':
        return ''
    vault = _vault()
    entry = ct.POINTER(Credential)()
    if not vault.CredReadW(TARGET, GENERIC, 0, ct.byref(entry)):
        if ct.get_last_error() == NOT_FOUND:
            return ''
        raise ct.WinError(ct.get_last_error())
    try:
        data = entry.contents
        return ct.string_at(data.CredentialBlob, data.CredentialBlobSize).decode('utf-16-le')
    finally:
        vault.CredFree(entry)


def save(key):
    vault = _vault()
    blob = ct.create_string_buffer(key.encode('utf-16-le'))
    entry = Credential(Type=GENERIC, TargetName=TARGET, UserName='codyssey',
                       CredentialBlobSize=ct.sizeof(blob) - 1, CredentialBlob=ct.addressof(blob),
                       Persist=LOCAL_MACHINE)
    if not vault.CredWriteW(ct.byref(entry), 0):
        raise ct.WinError(ct.get_last_error())


def forget():
    vault = _vault()
    if not vault.CredDeleteW(TARGET, GENERIC, 0) and ct.get_last_error() != NOT_FOUND:
        raise ct.WinError(ct.get_last_error())
