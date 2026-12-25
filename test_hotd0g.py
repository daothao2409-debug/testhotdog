#!/usr/bin/env python3
"""test_hotd0g.py v2 — use objc_getProtocol, dlopen framework first"""
import ctypes

objc = ctypes.CDLL('/usr/lib/libobjc.A.dylib')
objc.objc_getClass.restype = ctypes.c_void_p
objc.objc_getClass.argtypes = [ctypes.c_char_p]
objc.sel_registerName.restype = ctypes.c_void_p
objc.sel_registerName.argtypes = [ctypes.c_char_p]
objc.objc_getProtocol.restype = ctypes.c_void_p
objc.objc_getProtocol.argtypes = [ctypes.c_char_p]

MSG = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
print("objc_msgSend: 0x%x" % MSG)

def _sel(s):
    return objc.sel_registerName(s.encode())

def call(restype, argtypes, obj, selname, *args):
    fn = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes)(MSG)
    return fn(obj, _sel(selname), *args)

print("\n[1] NSString")
NSString = objc.objc_getClass(b'NSString')
print("  NSString: 0x%x" % (NSString or 0))
if not NSString:
    raise SystemExit("FAIL: no objc bridge")

print("\n[2] stringWithUTF8String + length")
s = call(ctypes.c_void_p, [ctypes.c_char_p], NSString,
         'stringWithUTF8String:', b'hello')
print("  s: 0x%x" % (s or 0))
ln = call(ctypes.c_uint64, [], s, 'length')
print("  length: %d" % ln)
if ln != 5:
    print("  WARN: expected 5, got %d — ABI issue?" % ln)

print("\n[3] dlopen frameworks (VoiceShortcuts + deps)")
dyld = ctypes.CDLL('/usr/lib/system/libdyld.dylib')
dyld.dlopen.restype = ctypes.c_void_p
dyld.dlopen.argtypes = [ctypes.c_char_p, ctypes.c_int]
RTLD_NOW = 2
FW = [
    b'/System/Library/PrivateFrameworks/LinkMetadata.framework/LinkMetadata',
    b'/System/Library/PrivateFrameworks/LinkServices.framework/LinkServices',
    b'/System/Library/PrivateFrameworks/WorkflowKit.framework/WorkflowKit',
    b'/System/Library/PrivateFrameworks/VoiceShortcuts.framework/VoiceShortcuts',
    b'/System/Library/Frameworks/FileProvider.framework/FileProvider',
]
for fw in FW:
    h = dyld.dlopen(fw, RTLD_NOW)
    print("  %-55s 0x%x" % (fw.split(b'/')[-1].decode(), h or 0))

print("\n[4] objc_getProtocol VCVoiceShortcutManagerXPCInterface")
proto = objc.objc_getProtocol(b'VCVoiceShortcutManagerXPCInterface')
print("  proto: 0x%x" % (proto or 0))

if not proto:
    print("  trying alternate names...")
    for name in [b'VCVoiceShortcutManagerInterface',
                 b'VCVoiceShortcutClientXPCInterface',
                 b'WFVoiceShortcutClientXPCInterface']:
        proto = objc.objc_getProtocol(name)
        print("  %-45s -> 0x%x" % (name.decode(), proto or 0))
        if proto:
            break

if not proto:
    print("  FAIL: no protocol found — framework not loaded or name differs")
    raise SystemExit(1)

print("\n[5] NSXPCConnection init")
NSXPC = objc.objc_getClass(b'NSXPCConnection')
print("  class: 0x%x" % (NSXPC or 0))
alloc = call(ctypes.c_void_p, [], NSXPC, 'alloc')
svc = call(ctypes.c_void_p, [ctypes.c_char_p], NSString,
           'stringWithUTF8String:', b'com.apple.siri.VoiceShortcuts.xpc')
conn = call(ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_uint64],
            alloc, 'initWithMachServiceName:options:', svc, 0)
print("  conn: 0x%x" % (conn or 0))
if not conn:
    raise SystemExit("FAIL: NSXPCConnection init")

print("\n[6] interface + setRemoteObjectInterface + resume")
NSXPCIface = objc.objc_getClass(b'NSXPCInterface')
iface = call(ctypes.c_void_p, [ctypes.c_void_p], NSXPCIface,
             'interfaceWithProtocol:', proto)
print("  iface: 0x%x" % (iface or 0))
call(None, [ctypes.c_void_p], conn, 'setRemoteObjectInterface:', iface)
print("  setRemoteObjectInterface: OK")
call(None, [], conn, 'resume')
print("  resume: OK")

print("\n★ TEST 1 PASS — ObjC bridge + XPC active")
print("  → next: bookmark creation + block construction + resolveBookmarkData")
