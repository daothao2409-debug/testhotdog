#!/usr/bin/env python3
"""test_hotd0g.py v12 — _Block_copy re-signs invoke (PAC fix)"""
import ctypes, os, sys, faulthandler

FH = os.path.expanduser("~/Documents/v12_fh.txt")
try: faulthandler.enable(file=open(FH, "w"))
except: pass

MARKER = os.path.expanduser("~/Documents/v12_marker.txt")
try: os.unlink(MARKER)
except: pass

def log(m):
    try: os.write(2, (m + "\n").encode())
    except: pass
    try:
        with open(MARKER, "a") as f: f.write(m + "\n"); f.flush()
    except: pass

log("v12 start")

libblocks = ctypes.CDLL('/usr/lib/system/libsystem_blocks.dylib')
objc = ctypes.CDLL('/usr/lib/libobjc.A.dylib')
objc.objc_getClass.restype = ctypes.c_void_p
objc.objc_getClass.argtypes = [ctypes.c_char_p]
objc.sel_registerName.restype = ctypes.c_void_p
objc.sel_registerName.argtypes = [ctypes.c_char_p]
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

libc = ctypes.CDLL('libSystem.dylib')
libc.malloc.restype = ctypes.c_void_p
libc.malloc.argtypes = [ctypes.c_size_t]

try:
    Block_copy = libblocks._Block_copy
    Block_copy.restype = ctypes.c_void_p
    Block_copy.argtypes = [ctypes.c_void_p]
    log("_Block_copy available")
except AttributeError:
    log("FATAL: _Block_copy not available")
    sys.exit(1)

sb = to_int(objc.objc_getClass(b'__NSStackBlock__'))
mb = to_int(objc.objc_getClass(b'__NSMallocBlock__'))
log("stack_block=0x%x malloc_block=0x%x" % (sb, mb))

CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint64, ctypes.c_void_p)
fired = []
def on_enum(blk, obj, idx, stop_ptr):
    fired.append(idx)
    log("  CB fired idx=%d" % idx)
    if stop_ptr:
        try: ctypes.c_bool.from_address(stop_ptr).value = True
        except: pass

cb = CB(on_enum)
cb_addr = to_int(ctypes.cast(cb, ctypes.c_void_p))
log("cb_addr: 0x%x" % cb_addr)

desc = libc.malloc(16)
desc_addr = to_int(desc)
ctypes.c_uint64.from_address(desc_addr).value = 0
ctypes.c_uint64.from_address(desc_addr + 8).value = 32
log("desc: 0x%x (reserved=0 size=32)" % desc_addr)

# Raw block — flags=0 forces _Block_copy to actually copy (not early-return)
blk = libc.malloc(32)
blk_addr = to_int(blk)
ctypes.c_uint64.from_address(blk_addr).value = sb  # __NSStackBlock__ class
ctypes.c_uint32.from_address(blk_addr + 8).value = 0  # flags: NOT global, NOT needs_free
ctypes.c_uint32.from_address(blk_addr + 12).value = 0
ctypes.c_uint64.from_address(blk_addr + 16).value = cb_addr  # UNSIGNED
ctypes.c_uint64.from_address(blk_addr + 24).value = desc_addr
log("raw blk: 0x%x (isa=stack_block flags=0 invoke=unsigned)" % blk_addr)

log("")
log("STAGE 1: _Block_copy(raw) → re-signed heap block")
try:
    signed_blk = to_int(Block_copy(blk_addr))
    log("  signed_blk: 0x%x" % signed_blk)
    if not signed_blk:
        log("  FAIL: NULL")
        sys.exit(1)
    if signed_blk == blk_addr:
        log("  WARN: returned same pointer (no copy happened)")
    else:
        log("  heap copy created at 0x%x" % signed_blk)
    isa = ctypes.c_uint64.from_address(signed_blk).value
    log("  signed_blk->isa = 0x%x" % isa)
    if isa == mb:
        log("  ✓ isa=__NSMallocBlock__ — copy + re-sign complete")
    elif isa == sb:
        log("  isa=__NSStackBlock__ — no copy?")
    else:
        log("  isa unknown (malloc_block=0x%x stack_block=0x%x)" % (mb, sb))
    invoke_raw = ctypes.c_uint64.from_address(signed_blk + 16).value
    log("  signed_blk->invoke = 0x%x (raw cb_addr=0x%x)" % (invoke_raw, cb_addr))
    if invoke_raw != cb_addr:
        log("  ✓ invoke CHANGED — PAC-signed by _Block_copy")
    else:
        log("  invoke unchanged — maybe not arm64e PAC sign")
except Exception as e:
    log("  EXC: %r" % (e,))
    sys.exit(1)

log("")
log("STAGE 2: [signed_blk class] — verify ObjC sees valid block")
try:
    cls = send(ctypes.c_void_p, [], signed_blk, 'class')
    log("  class = 0x%x (expect __NSMallocBlock__ = 0x%x)" % (to_int(cls), mb))
except Exception as e:
    log("  EXC: %r" % (e,))

log("")
log("STAGE 3: enumerateObjectsUsingBlock with signed_blk")
try:
    NSMutableArray = objc.objc_getClass(b'NSMutableArray')
    NSNumber = objc.objc_getClass(b'NSNumber')
    ma = send(ctypes.c_void_p, [], NSMutableArray, 'array')
    for i in [100, 200, 300]:
        n = send(ctypes.c_void_p, [ctypes.c_int64], NSNumber, 'numberWithInt:', i)
        send(None, [ctypes.c_void_p], ma, 'addObject:', n)

    fired.clear()
    send(None, [ctypes.c_void_p], ma, 'enumerateObjectsUsingBlock:', signed_blk)
    log("  fired=%d (expect 3)" % len(fired))
    if len(fired) > 0:
        log("  ★★★ BLOCK WORKS via _Block_copy")
    else:
        log("  fired=0 — block object created but not invoked?")
except Exception as e:
    log("  EXC: %r" % (e,))

log("")
log("v12 done")
