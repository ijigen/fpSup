"""Minimal GDB remote-serial client for EmuFP (QEMU gdbstub started at runtime with HMP `gdbserver unix:PATH,server=on,wait=off`).
Breakpoints / watchpoints, continue, registers, memory. ARM32: g = r0..r15 (+cpsr)."""
import socket, struct, time

class RSP:
    def __init__(self, path, timeout=60):
        self.s = socket.socket(socket.AF_UNIX); self.s.settimeout(timeout); self.s.connect(path); self.buf = b''
        self.send('QStartNoAckMode'); self.noack = True
    def _raw(self, data):
        self.s.sendall(b'$' + data + b'#' + b'%02x' % (sum(data) & 0xFF))
    def _recv(self):
        while True:
            i = self.buf.find(b'$')
            if i >= 0:
                j = self.buf.find(b'#', i)
                if j >= 0 and len(self.buf) >= j + 3:
                    pkt = self.buf[i + 1:j]; self.buf = self.buf[j + 3:]
                    if not getattr(self, 'noack', False): self.s.sendall(b'+')
                    return pkt.decode('latin1')
            self.buf += self.s.recv(65536)
    def send(self, cmd):
        self._raw(cmd.encode()); return self._recv()
    def interrupt(self):
        self.s.sendall(b'\x03'); return self._recv()
    def regs(self):
        g = bytes.fromhex(self.send('g'))
        return list(struct.unpack_from('<16I', g)) + [struct.unpack_from('<I', g, len(g) - 4)[0]]
    def mem(self, addr, n):
        out = b''
        while n:
            k = min(n, 1024); r = self.send('m%x,%x' % (addr, k))
            if r.startswith('E'): raise IOError('m %x: %s' % (addr, r))
            out += bytes.fromhex(r); addr += k; n -= k
        return out
    def words(self, addr, n): return list(struct.unpack('<%dI' % n, self.mem(addr, 4 * n)))
    def z(self, kind, addr, ln=4, on=True): return self.send('%s%d,%x,%x' % ('Z' if on else 'z', kind, addr, ln))
    def cont(self, timeout=None):
        if timeout: self.s.settimeout(timeout)
        self._raw(b'c')
        return self._recv()
