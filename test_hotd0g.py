#!/usr/bin/env python3
"""test_hotd0g.py v13 — CFUNCTYPE callability isolation"""
import ctypes, os, sys, faulthandler

FH = os.path.expanduser("~/Documents/v13_fh.txt")
try: faulthandler.enable(file=open(FH, "w"))
except: pass

MARKER = os.path.expanduser("~/Documents/v13_marker.txt")
try: os.unlink(MARKER)
except: pass

def log(m):
    try: os.write(2, (m + "\n").encode())
    except: pass
    try:
        with open(MARKER, "a") as f: f.write(m + "\n"); f.flush()
    except: pass

log("v13 start")

objc = ctypes.CDLL('/usr/lib/libobjc.A.dylib')
objc.objc_getClass.restype = ctypes.c_void_p
objc.objc_getClass.argtypes = [ctypes.c_char_p]
objc.sel_registerName.restype = ctypes.c_void_p
objc.sel_registerName.argtypes = [ctypes.c_char_p]
objc.objc_allocateClassPair.restype = ctypes.c_void_p
objc.objc_allocateClassPair.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
objc.objc_registerClassPair.restype = None
objc.objc_registerClassPair.argtypes = [ctypes.c_void_p]
objc.class_addMethod.restype = ctypes.c_bool
objc.class_addMethod.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p]
objc.class_getMethodImplementation.restype = ctypes.c_void_p
objc.class_getMethodImplementation.argtypes = [ctypes.c_void_p, ctypes.c_void_p]

MSG = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value

def to_int(p):
    if p is None: return 0
    if isinstance(p, int): return p
    try:
        v = p.value
        return 0 if v is None else int(v)
    except: return 0

def send(ret, argtypes, obj, selname, *args):
    fn = ctypes.CFUNCTYPE(ret, ctypes.c_void_p, ctypes.c_void_p, *argtypes)(MSG)
    return fn(obj, objc.sel_registerName(selname.encode()), *args)

# STAGE 1: basic CFUNCTYPE call
log("")
log("STAGE 1: basic CFUNCTYPE callback")
def cb1(a, b, c, d):
    log("  cb1 called: %s %s %s %s" % (a, b, c, d))

CB_T = ctypes.CFUNCTYPE(None, c_void_p, c_void_p, c_uint64, c_void_p)
try:
    cb1_obj = CB_T(cb1)
    log("  cb1_obj addr: 0x%x" % to_int(ctypes.cast(cb1_obj, ctypes.c_void_p)))
    cb1_obj(1, 2, 3, 4)
    log("  PASS basic CFUNCTYPE")
except Exception as e:
    log("  EXC: %r" % (e,))
    log("  FAIL FATAL: CFUNCTYPE broken")
    sys.exit(1)

# STAGE 2: recreated CFUNCTYPE from int
log("")
log("STAGE 2: recreated CFUNCTYPE from int")
cb1_addr = to_int(ctypes.cast(cb1_obj, ctypes.c_void_p))
try:
    cb1_re = CB_T(cb1_addr)
    cb1_re(1, 2, 3, 4)
    log("  PASS recreated CFUNCTYPE")
except Exception as e:
    log("  EXC: %r" % (e,))
    log("  FAIL recreated CFUNCTYPE — libffi raw addr broken")

# STAGE 3: class_addMethod + objc_msgSend
log("")
log("STAGE 3: CFUNCTYPE as ObjC IMP via class_addMethod")

CB_SIG = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
def fake_imp(self, sel):
    log("  FAKE IMP CALLED")
    return 0

cb_imp = CB_SIG(fake_imp)
cb_imp_addr = to_int(ctypes.cast(cb_imp, ctypes.c_void_p))
log("  cb_imp_addr: 0x%x" % cb_imp_addr)

nsobject = to_int(objc.objc_getClass(b'NSObject'))
new_cls = to_int(objc.objc_allocateClassPair(nsobject, b'TestPA', 0))
log("  new_cls: 0x%x" % new_cls)

test_sel = objc.sel_registerName(b'testMethodPA')
added = objc.class_addMethod(new_cls, test_sel, cb_imp_addr, b'@@:')
log("  class_addMethod: %s" % added)

objc.objc_registerClassPair(new_cls)

signed_imp = to_int(objc.class_getMethodImplementation(new_cls, test_sel))
log("  IMP from runtime: 0x%x" % signed_imp)
log("  raw CFUNCTYPE:    0x%x" % cb_imp_addr)
if signed_imp != cb_imp_addr:
    log("  IMP SIGNED, diff=0x%x" % (signed_imp ^ cb_imp_addr))
    log("  PAC bits upper 16: 0x%x" % ((signed_imp >> 48) & 0xffff))

try:
    obj = send(ctypes.c_void_p, [], new_cls, 'alloc')
    obj2 = send(ctypes.c_void_p, [], to_int(obj), 'init')
    log("  calling testMethodPA via objc_msgSend...")
    result = send(ctypes.c_void_p, [], to_int(obj2), 'testMethodPA')
    log("  result: 0x%x" % to_int(result))
    log("  PASS objc_msgSend called CFUNCTYPE IMP")
except Exception as e:
    log("  EXC: %r" % (e,))
    log("  FAIL objc_msgSend->CFUNCTYPE crashed")

log("")
log("v13 done")
