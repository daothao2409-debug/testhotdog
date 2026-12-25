#!/usr/bin/env python3
"""test_hotd0g.py v5 — SAFE block test, no invoke via ObjC"""
import ctypes, faulthandler, os, sys

# faulthandler -> file so crash info survives
try:
    fh_path = os.path.expanduser("~/Documents/fh.log")
    faulthandler.enable(file=open(fh_path, "w"))
    print("faulthandler -> %s" % fh_path, flush=True)
except Exception as e:
    print("faulthandler fail: %r" % (e,), flush=True)

objc = ctypes.CDLL('/usr/lib/libobjc.A.dylib')
objc.objc_getClass.restype = ctypes.c_void_p
objc.objc_getClass.argtypes = [ctypes.c_char_p]
objc.sel_registerName.restype = ctypes.c_void_p
objc.sel_registerName.argtypes = [ctypes.c_char_p]
objc.class_getName.restype = ctypes.c_char_p
objc.class_getName.argtypes = [ctypes.c_void_p]

MSG = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value

def _sel(s):
    return objc.sel_registerName(s.encode())

def call(restype, argtypes, obj, selname, *args):
    fn = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes)(MSG)
    return fn(obj, _sel(selname), *args)

libc = ctypes.CDLL('libSystem.dylib')
libc.dlsym.restype = ctypes.c_void_p
libc.dlsym.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
libc.malloc.restype = ctypes.c_void_p
libc.malloc.argtypes = [ctypes.c_size_t]

dyld = ctypes.CDLL('/usr/lib/system/libdyld.dylib')
dyld.dlopen.restype = ctypes.c_void_p
dyld.dlopen.argtypes = [ctypes.c_char_p, ctypes.c_int]


def safe_ptr(p):
    """print c_void_p or int safely"""
    if p is None:
        return 0
    try:
        return int(p)
    except Exception:
        return 0


print("\n=== STAGE 0: dlopen blocks lib ===", flush=True)
h = 0
try:
    h = dyld.dlopen(b'/usr/lib/system/libsystem_blocks.dylib', 2)
    print("  libsystem_blocks -> 0x%x" % safe_ptr(h), flush=True)
except Exception as e:
    print("  EXCEPTION: %r" % (e,), flush=True)

print("\n=== STAGE 1: isa discovery via dlsym ===", flush=True)
global_isa = 0
if h:
    for name in [b'_NSConcreteGlobalBlock', b'__NSConcreteGlobalBlock']:
        print("  dlsym(%s)..." % name.decode(), flush=True)
        try:
            s = libc.dlsym(h, name)
            print("    -> 0x%x" % safe_ptr(s), flush=True)
            if s and not global_isa:
                global_isa = safe_ptr(s)
                print("    ^ USING as isa", flush=True)
                break
        except Exception as e:
            print("    EXCEPTION: %r" % (e,), flush=True)

print("\n=== STAGE 2: isa discovery via objc_getClass ===", flush=True)
if not global_isa:
    for cname in [b'__NSGlobalBlock__', b'__NSGlobalBlock',
                  b'NSGlobalBlock', b'NSBlock',
                  b'_NSConcreteGlobalBlock']:
        print("  objc_getClass(%s)..." % cname.decode(), flush=True)
        try:
            cls = objc.objc_getClass(cname)
            print("    -> 0x%x" % safe_ptr(cls), flush=True)
            if cls and not global_isa:
                global_isa = safe_ptr(cls)
                print("    ^ USING as isa", flush=True)
                try:
                    nm = objc.class_getName(cls)
                    print("    class_getName: %r" % (nm,), flush=True)
                except Exception as e:
                    print("    class_getName fail: %r" % (e,), flush=True)
                break
        except Exception as e:
            print("    EXCEPTION: %r" % (e,), flush=True)

if not global_isa:
    print("\n✗ FATAL: no isa found, exiting cleanly", flush=True)
    print("  faulthandler log: %s" % fh_path, flush=True)
    sys.exit(1)

print("\n=== STAGE 3: build block, isa=0x%x ===" % global_isa, flush=True)

CB_TYPE = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p,
                            ctypes.c_uint64, ctypes.c_void_p)
fired = [0]
def on_enum(blk, obj, idx, stop_ptr):
    fired[0] += 1
    print("  CB FIRED #%d  idx=%d  obj=0x%x" % (fired[0], idx, safe_ptr(obj)), flush=True)

cb = CB_TYPE(on_enum)
cb_addr = ctypes.cast(cb, ctypes.c_void_p).value
print("  cb_addr: 0x%x" % safe_ptr(cb_addr), flush=True)

desc_mem = libc.malloc(16)
ctypes.memset(desc_mem, 0, 16)
ctypes.c_uint64.from_address(desc_mem + 8).value = 32
print("  desc_mem: 0x%x" % safe_ptr(desc_mem), flush=True)

blk_mem = libc.malloc(32)
ctypes.memset(blk_mem, 0, 32)
ctypes.c_uint64.from_address(blk_mem + 0).value = global_isa
ctypes.c_uint32.from_address(blk_mem + 8).value = (1 << 28)  # BLOCK_IS_GLOBAL
ctypes.c_uint32.from_address(blk_mem + 12).value = 0
ctypes.c_uint64.from_address(blk_mem + 16).value = cb_addr
ctypes.c_uint64.from_address(blk_mem + 24).value = desc_mem
print("  blk_mem: 0x%x" % safe_ptr(blk_mem), flush=True)
print("  block built (isa=0x%x invoke=0x%x desc=0x%x)" % (
    global_isa, safe_ptr(cb_addr), safe_ptr(desc_mem)), flush=True)

print("\n=== STAGE 4: direct invoke (bypass ObjC, test callback ABI) ===", flush=True)
print("  calling cb via invoke_fn...", flush=True)
try:
    invoke_fn = CB_TYPE(safe_ptr(cb_addr))
    invoke_fn(blk_mem, 0x12345678, 42, 0)
    print("  fired=%d (expect 1)" % fired[0], flush=True)
except Exception as e:
    print("  EXCEPTION: %r" % (e,), flush=True)

print("\n=== STAGE 5: SAFE — [blk class] ===", flush=True)
try:
    cls = call(ctypes.c_void_p, [], blk_mem, 'class')
    print("  class: 0x%x" % safe_ptr(cls), flush=True)
    if cls:
        try:
            nm = objc.class_getName(cls)
            print("  class_getName: %r" % (nm,), flush=True)
        except Exception as e:
            print("  class_getName fail: %r" % (e,), flush=True)
except Exception as e:
    print("  EXCEPTION: %r" % (e,), flush=True)

print("\n=== STAGE 6: SAFE — [blk retainCount] ===", flush=True)
try:
    rc = call(ctypes.c_uint64, [], blk_mem, 'retainCount')
    print("  retainCount: %d" % rc, flush=True)
except Exception as e:
    print("  EXCEPTION: %r" % (e,), flush=True)

print("\n=== STAGE 7: SAFE — [blk description] ===", flush=True)
try:
    desc = call(ctypes.c_void_p, [], blk_mem, 'description')
    print("  description: 0x%x" % safe_ptr(desc), flush=True)
    if desc:
        try:
            u8 = call(ctypes.c_char_p, [], desc, 'UTF8String')
            print("  desc string: %r" % (u8,), flush=True)
        except Exception as e:
            print("  UTF8String fail: %r" % (e,), flush=True)
except Exception as e:
    print("  EXCEPTION: %r" % (e,), flush=True)

print("\n=== STAGE 8: SKIPPED — enumerateObjectsUsingBlock (risky) ===", flush=True)
print("  run v6 for this test after stages 0-7 confirmed OK", flush=True)

print("\n=== v5 DONE ===", flush=True)
print("  faulthandler log: %s" % fh_path, flush=True)
print("  if crashed: cat %s" % fh_path, flush=True)
