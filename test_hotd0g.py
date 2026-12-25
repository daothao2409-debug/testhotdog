#!/usr/bin/env python3
"""test_hotd0g.py v7 — fix to_int (int vs c_void_p), dlopen blocks first"""
import ctypes, os, sys

MARKER = os.path.expanduser("~/Documents/v7_marker.txt")
try: os.unlink(MARKER)
except: pass

def log(msg):
    try: os.write(2, (msg + "\n").encode())
    except: pass
    try:
        with open(MARKER, "a") as f:
            f.write(msg + "\n"); f.flush()
    except: pass

log("v7 start")

# Load blocks runtime BEFORE objc_getClass
try:
    blocks = ctypes.CDLL('/usr/lib/system/libsystem_blocks.dylib')
    log("libsystem_blocks CDLL loaded")
except Exception as e:
    log("blocks CDLL fail: %r" % (e,))
    try:
        dyld = ctypes.CDLL('/usr/lib/system/libdyld.dylib')
        dyld.dlopen.restype = ctypes.c_void_p
        dyld.dlopen.argtypes = [ctypes.c_char_p, ctypes.c_int]
        h = dyld.dlopen(b'/usr/lib/system/libsystem_blocks.dylib', 2)
        log("dlopen blocks: 0x%x" % (h or 0))
    except Exception as e2:
        log("dlopen fail: %r" % (e2,))

objc = ctypes.CDLL('/usr/lib/libobjc.A.dylib')
objc.objc_getClass.restype = ctypes.c_void_p
objc.objc_getClass.argtypes = [ctypes.c_char_p]
objc.class_getName.restype = ctypes.c_char_p
objc.class_getName.argtypes = [ctypes.c_void_p]

try:
    objc.objc_lookUpClass.restype = ctypes.c_void_p
    objc.objc_lookUpClass.argtypes = [ctypes.c_char_p]
    HAVE_LOOKUP = True
except:
    HAVE_LOOKUP = False

def to_int(p):
    """Convert ctypes return (could be int OR c_void_p OR None) to int."""
    if p is None:
        return 0
    if isinstance(p, int):
        return p
    try:
        v = p.value
        return 0 if v is None else int(v)
    except:
        return 0

log("objc configured, HAVE_LOOKUP=%s" % HAVE_LOOKUP)

# SANITY — NSObject must exist
nsobject = objc.objc_getClass(b'NSObject')
val = to_int(nsobject)
log("sanity: NSObject raw=%r type=%s int=0x%x" % (
    nsobject, type(nsobject).__name__, val))

if val == 0:
    log("FAIL: NSObject nil — objc bridge broken, stop")
    sys.exit(1)

log("")
log("block class discovery:")

FOUND = None
NAMES = [
    b'__NSGlobalBlock__',
    b'__NSGlobalBlock',
    b'NSGlobalBlock',
    b'_NSConcreteGlobalBlock',
    b'__NSConcreteGlobalBlock',
    b'__NSStackBlock__',
    b'__NSMallocBlock__',
    b'__NSBlock__',
    b'NSBlock',
    b'__NSBlock',
]

for name in NAMES:
    try:
        cls = objc.objc_getClass(name)
        v = to_int(cls)
        raw_type = type(cls).__name__
        log("  getClass %-30s -> 0x%-14x (type=%s)" % (
            name.decode(), v, raw_type))
        if v and not FOUND:
            FOUND = (name, v)
        if HAVE_LOOKUP:
            cls2 = objc.objc_lookUpClass(name)
            v2 = to_int(cls2)
            if v2 and v2 != v:
                log("    lookUpClass %-30s -> 0x%x" % (name.decode(), v2))
                if not FOUND:
                    FOUND = (name, v2)
    except Exception as e:
        log("  %-30s EXC: %r" % (name.decode(), e))

if FOUND:
    name, addr = FOUND
    log("")
    log("FOUND block class: %s @ 0x%x" % (name.decode(), addr))
    try:
        nm = objc.class_getName(ctypes.c_void_p(addr))
        log("class_getName: %r" % (nm,))
    except Exception as e:
        log("class_getName FAIL: %r" % (e,))
else:
    log("")
    log("NO block class found — objc_getClass/lookUpClass all failed")
    log("  means libsystem_blocks not initialized or class names differ")

log("v7 done")
sys.exit(0)
