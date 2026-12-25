#!/usr/bin/env python3
"""test_hotd0g.py — ObjC bridge + XPC prerequisite test"""
import ctypes

objc = ctypes.CDLL('/usr/lib/libobjc.A.dylib')
objc.objc_getClass.restype = ctypes.c_void_p
objc.objc_getClass.argtypes = [ctypes.c_char_p]
objc.sel_registerName.restype = ctypes.c_void_p
objc.sel_registerName.argtypes = [ctypes.c_char_p]
objc.NSProtocolFromString.restype = ctypes.c_void_p
objc.NSProtocolFromString.argtypes = [ctypes.c_char_p]

MSG = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
print("objc_msgSend: 0x%x" % MSG)

def _sel(s):
    return objc.sel_registerName(s.encode())

def call(restype, argtypes, obj, selname, *args):
    fn = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes)(MSG)
    return fn(obj, _sel(selname), *args)

print("\n[1] NSString class")
NSString = objc.objc_getClass(b'NSString')
print("  NSString: 0x%x" % (NSString or 0))
if not NSString:
    raise SystemExit("FAIL: no objc bridge")

print("\n[2] +stringWithUTF8String:")
s = call(ctypes.c_void_p, [ctypes.c_char_p], NSString,
         'stringWithUTF8String:', b'hello')
print("  s: 0x%x" % (s or 0))

print("\n[3] -length")
ln = call(ctypes.c_uint64, [], s, 'length')
print("  length: %d (expect 5)" % ln)

print("\n[4] NSXPCConnection")
NSXPC = objc.objc_getClass(b'NSXPCConnection')
print("  class: 0x%x" % (NSXPC or 0))
alloc = call(ctypes.c_void_p, [], NSXPC, 'alloc')
print("  alloc: 0x%x" % (alloc or 0))

print("\n[5] -initWithMachServiceName:options:")
svc = call(ctypes.c_void_p, [ctypes.c_char_p], NSString,
           'stringWithUTF8String:', b'com.apple.siri.VoiceShortcuts.xpc')
conn = call(ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_uint64],
            alloc, 'initWithMachServiceName:options:', svc, 0)
print("  conn: 0x%x" % (conn or 0))

print("\n[6] dlopen VoiceShortcuts")
dyld = ctypes.CDLL('/usr/lib/system/libdyld.dylib')
dyld.dlopen.restype = ctypes.c_void_p
dyld.dlopen.argtypes = [ctypes.c_char_p, ctypes.c_int]
h = dyld.dlopen(b'/System/Library/PrivateFrameworks/VoiceShortcuts.framework/VoiceShortcuts', 2)
print("  dlopen: 0x%x" % (h or 0))

print("\n[7] NSProtocolFromString")
proto = objc.NSProtocolFromString(b'VCVoiceShortcutManagerXPCInterface')
print("  proto: 0x%x" % (proto or 0))

if not proto:
    print("  (protocol not found - framework may need more deps)")
    raise SystemExit("partial pass - no protocol")

if not conn:
    raise SystemExit("FAIL: NSXPCConnection init failed")

print("\n[8] interfaceWithProtocol: + setRemoteObjectInterface: + resume")
NSXPCIface = objc.objc_getClass(b'NSXPCInterface')
print("  NSXPCInterface: 0x%x" % (NSXPCIface or 0))
iface = call(ctypes.c_void_p, [ctypes.c_void_p], NSXPCIface,
             'interfaceWithProtocol:', proto)
print("  iface: 0x%x" % (iface or 0))
call(None, [ctypes.c_void_p], conn, 'setRemoteObjectInterface:', iface)
print("  setRemoteObjectInterface: OK")
call(None, [], conn, 'resume')
print("  resume: OK")

print("\n★ TEST 1 PASS — ObjC bridge + XPC active")
print("  → next: bookmark creation, block construction, resolveBookmarkData")
