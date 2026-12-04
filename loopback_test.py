import socket, threading, time

result = {}

def server():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('127.0.0.1', 0))          # port 0 = random OS-assigned port
    s.listen(1)
    result['port'] = s.getsockname()[1]
    try:
        conn, _ = s.accept()
        conn.sendall(b'OK')
        conn.close()
    except Exception:
        pass
    s.close()

t = threading.Thread(target=server, daemon=True)
t.start()
time.sleep(0.3)

c = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
c.settimeout(3)
t0 = time.time()
try:
    c.connect(('127.0.0.1', result['port']))
    print('RESULT: OK, recv=%r, elapsed=%.3fs' % (c.recv(10), time.time() - t0))
except Exception as e:
    print('RESULT: FAIL %s, elapsed=%.3fs' % (type(e).__name__, time.time() - t0))
c.close()
