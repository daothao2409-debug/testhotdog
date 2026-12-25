#!/usr/bin/env python3
"""test_hotd0g.py v6 — objc_getClass only, no dlsym for isa"""
import ctypes, os, sys

MARKER = os.path.expanduser("~/Documents/v6_marker.txt")

def log(msg):
    try: os.write(2, (msg + "\n").encode())
    except: pass
    try:
        with open(MARKER, "a") as f:
            f.write(msg + "\n")
            f.flush()
    except: pass

try: os.unlink(MARKER)
except: pass

log("v6 start")

objc = ctypes.CDLL('/usr/lib/libobjc.A.dylib')
objc.objc_getClass.restype = ctypes.c_void_p
objc.objc_getClass.argtypes = [ctypes.c_char_p]
objc.class_getName.restype = ctypes.c_char_p
objc.class_getName.argtypes = [ctypes.c_void_p]
log("objc configured")

def get_int(p):
    if p is None: return 0
    try:
        v = p.value
        return 0 if v is None else int(v)
    except:
        return 0

NAMES = [b'__NSGlobalBlock__', b'NSBlock', b'__NSBlock',
         b'__NSStackBlock__', b'__NSMallocBlock__',
         b'NSGlobalBlock', b'_NSConcreteGlobalBlock', b'NSObject']

log("class discovery:")

block_cls = 0
for name in NAMES:
    try:
        cls = objc.objc_getClass(name)
        val = get_int(cls)
        log("  %-30s -> 0x%x" % (name.decode(), val))
        if val and not block_cls and b'Global' in name:
            block_cls = val
            log("    ^ block_cls set")
    except Exception as e:
        log("  %-30s EXCEPTION: %r" % (name.decode(), e))

if block_cls:
    log("class_getName(block_cls):")
    try:
        nm = objc.class_getName(ctypes.c_void_p(block_cls))
        log("  -> %r" % (nm,))
    except Exception as e:
        log("  FAIL: %r" % (e,))

log("v6 done")
log("marker file: %s" % MARKER)
sys.exit(0)
