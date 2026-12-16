"""DirectShow 카메라 목록 (OpenCV CAP_DSHOW 번호 순서, USB 장치 경로 포함). 카메라를 열지 않는다.

OpenCV는 번호만 알고, 번호는 재부팅·USB 재연결 때 바뀐다. 같은 카메라(D435) 2대는 장치 경로로만 구별된다.
장치 경로는 꽂은 USB 포트에 딸린 값이라, 포트를 옮기면 바뀐다.

  python dshow_cameras.py     목록 출력 (번호, 장치 경로)
"""
import ctypes as C
import uuid

# COM vtable 자리: IUnknown 0~2, ICreateDevEnum 3, IEnumMoniker Next 3, IMoniker GetDisplayName 20
_RELEASE, _CREATE_ENUM, _NEXT, _DISPLAY_NAME = 2, 3, 3, 20


def _guid(text):
    return (C.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


def _call(obj, slot, *args):
    vtable = C.cast(obj, C.POINTER(C.POINTER(C.c_void_p)))[0]
    fn = C.WINFUNCTYPE(C.c_long, C.c_void_p, *([C.c_void_p] * len(args)))(vtable[slot])
    return fn(obj, *[C.cast(a, C.c_void_p) if isinstance(a, C._Pointer) else a for a in args])


def list_cameras():
    """[장치 경로(소문자), ...] - 목록 안의 순서가 OpenCV DirectShow 번호"""
    ole = C.windll.ole32
    ole.CoTaskMemFree.argtypes = [C.c_void_p]
    ole.CoInitialize(None)
    dev_enum, monikers, ctx = C.c_void_p(), C.c_void_p(), C.c_void_p()
    if ole.CoCreateInstance(_guid("62BE5D10-60EB-11D0-BD3B-00A0C911CE86"), None, 1,
                            _guid("29840822-5B84-11D0-BD3B-00A0C911CE86"), C.byref(dev_enum)):
        raise OSError("DirectShow 카메라 목록을 열 수 없습니다")
    names = []
    try:
        category = _guid("860BB310-5D01-11D0-BD3B-00A0C911CE86")
        # S_FALSE(1) = 카메라 없음
        if _call(dev_enum, _CREATE_ENUM, C.pointer(category), C.pointer(monikers), 0) != 0:
            return names
        ole.CreateBindCtx(0, C.byref(ctx))
        while True:
            m = C.c_void_p()
            if _call(monikers, _NEXT, 1, C.pointer(m), None) != 0:
                return names
            text = C.c_void_p()
            ok = _call(m, _DISPLAY_NAME, ctx, None, C.pointer(text)) == 0 and text.value
            names.append(C.wstring_at(text.value).lower() if ok else "")
            if ok:
                ole.CoTaskMemFree(text)
            _call(m, _RELEASE)
    finally:
        for obj in (ctx, monikers, dev_enum):
            if obj.value:
                _call(obj, _RELEASE)


def find_camera(device):
    """장치 경로에 device가 들어 있는 카메라의 DirectShow 번호. 없으면 None"""
    for i, name in enumerate(list_cameras()):
        if device.lower() in name:
            return i
    return None


if __name__ == "__main__":
    for i, name in enumerate(list_cameras()):
        print(i, name)
