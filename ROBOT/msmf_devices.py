"""Media Foundation camera list (OpenCV CAP_MSMF index order) with USB device paths. Opens no camera.

Copied unchanged (below this docstring) from pack-production vision-ai src/msmf_devices.py (V1 uses it the same way).
R1 opens its QR camera through Media Foundation since 12/19: DirectShow gave black 1280x720 frames.

  python msmf_devices.py     list (index, name, device path)
"""
from __future__ import annotations

import ctypes as C
import sys
import uuid


def _guid(text: str):
    return (C.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


_SOURCE_TYPE = _guid("c60ac5fe-252a-478f-a0ef-bc8fa5f7cad3")
_VIDEO_CAPTURE = _guid("8ac3587a-4ae7-42d8-99e0-0a6013eef90f")
_FRIENDLY_NAME = _guid("60d0e559-52f8-4fa2-bbce-acdb34a8ec01")
_SYMBOLIC_LINK = _guid("58f0aad8-22bf-4f8a-bb3d-d2c4978c6e2f")
_MF_VERSION = 0x00020070
# COM vtable slots: IUnknown 0-2, then IMFAttributes
_RELEASE, _GET_ALLOCATED_STRING, _SET_GUID = 2, 13, 24


def _call(obj: C.c_void_p, slot: int, *typed_args) -> int:
    vtable = C.cast(obj, C.POINTER(C.POINTER(C.c_void_p)))[0]
    fn = C.WINFUNCTYPE(C.c_long, C.c_void_p, *([C.c_void_p] * len(typed_args)))(vtable[slot])
    return fn(obj, *typed_args)


def _check(hr: int, what: str) -> None:
    if hr < 0:
        raise OSError(f"{what} failed: 0x{hr & 0xFFFFFFFF:08X}")


def list_msmf_devices() -> list[dict]:
    """Return [{index, name, device_path}] for every Media Foundation video source."""
    if sys.platform != "win32":
        return []
    ole32, mfplat, mf = C.WinDLL("ole32"), C.WinDLL("mfplat"), C.WinDLL("mf")
    ole32.CoTaskMemFree.argtypes = [C.c_void_p]
    ole32.CoTaskMemFree.restype = None

    def read_string(obj: C.c_void_p, key) -> str:
        text, length = C.c_void_p(), C.c_uint32()
        if _call(obj, _GET_ALLOCATED_STRING, C.byref(key), C.byref(text), C.byref(length)) < 0:
            return ""
        try:
            return C.wstring_at(text.value, length.value)
        finally:
            ole32.CoTaskMemFree(text)

    co_hr = ole32.CoInitializeEx(None, 0)  # fails harmlessly if the thread already chose a COM mode
    try:
        _check(mfplat.MFStartup(_MF_VERSION, 0), "MFStartup")
        try:
            attrs = C.c_void_p()
            _check(mfplat.MFCreateAttributes(C.byref(attrs), 1), "MFCreateAttributes")
            try:
                _check(_call(attrs, _SET_GUID, C.byref(_SOURCE_TYPE), C.byref(_VIDEO_CAPTURE)), "SetGUID")
                items, count = C.POINTER(C.c_void_p)(), C.c_uint32()
                _check(mf.MFEnumDeviceSources(attrs, C.byref(items), C.byref(count)), "MFEnumDeviceSources")
                found = []
                for i in range(count.value):
                    dev = C.c_void_p(items[i])
                    found.append({
                        "index": i,
                        "name": read_string(dev, _FRIENDLY_NAME),
                        "device_path": read_string(dev, _SYMBOLIC_LINK),
                    })
                    _call(dev, _RELEASE)
                ole32.CoTaskMemFree(C.cast(items, C.c_void_p))
                return found
            finally:
                _call(attrs, _RELEASE)
        finally:
            mfplat.MFShutdown()
    finally:
        if co_hr >= 0:
            ole32.CoUninitialize()


if __name__ == "__main__":
    for d in list_msmf_devices():
        print(d["index"], d["name"], d["device_path"])
