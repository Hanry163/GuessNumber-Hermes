"""
network_discovery.py - 局域网发现与通信模块
使用 UDP 广播发现服务器，TCP 进行游戏通信
"""
import socket
import threading
import json
import time
import random

# --- 网络常量 ---
DISCOVERY_PORT = 45678     # UDP 发现端口
GAME_PORT = 45679          # TCP 游戏通信端口
BROADCAST_ADDR = '255.255.255.255'

# 消息类型
MSG_DISCOVERY_REQ = 'discovery_req'     # 客户端发现服务器请求
MSG_DISCOVERY_RESP = 'discovery_resp'   # 服务器响应
MSG_HELLO = 'hello'                      # 客户端加入
MSG_HELLO_ACK = 'hello_ack'             # 服务器确认加入
MSG_CLIENT_LIST = 'client_list'         # 服务器发送在线的客户端列表
MSG_GAME_START = 'game_start'           # 服务器通知游戏开始
MSG_GUESS = 'guess'                     # 客户端发送猜测
MSG_GUESS_RESULT = 'guess_result'       # 服务器返回猜测结果
MSG_GAME_OVER = 'game_over'             # 服务器通知游戏结束，公布胜者
MSG_NEW_ROUND = 'new_round'            # 服务器通知新一轮
MSG_SERVER_TRANSFER = 'server_transfer' # 服务器转移
MSG_SERVER_TRANSFER_ACK = 'server_transfer_ack'  # 接收服务器角色确认
MSG_PING = 'ping'
MSG_PONG = 'pong'
MSG_ACCEPT_PLAYERS = 'accept_players'   # 服务器发布可参与玩家列表
MSG_PLAYER_READY = 'player_ready'       # 玩家准备好
MSG_CLIENT_LEAVE = 'client_leave'       # 客户端离开


class NetworkDiscovery:
    """UDP 广播发现服务"""

    def __init__(self, on_server_found=None):
        self.server_addr = None
        self.is_running = False
        self.on_server_found = on_server_found
        self._sock = None
        self._lock = threading.Lock()

    def start_discovery(self, timeout=3.0):
        """广播搜索网络中的服务器，返回 (ip, port) 或 None"""
        self.is_running = True
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            self._sock.settimeout(timeout)

            msg = json.dumps({'type': MSG_DISCOVERY_REQ, 'timestamp': time.time()})
            self._sock.sendto(msg.encode(), (BROADCAST_ADDR, DISCOVERY_PORT))

            start = time.time()
            while self.is_running and (time.time() - start) < timeout:
                try:
                    data, addr = self._sock.recvfrom(1024)
                    resp = json.loads(data.decode())
                    if resp.get('type') == MSG_DISCOVERY_RESP:
                        with self._lock:
                            self.server_addr = (addr[0], GAME_PORT)
                        if self.on_server_found:
                            self.on_server_found(self.server_addr)
                        return self.server_addr
                except socket.timeout:
                    break
            return None
        finally:
            self.stop()

    def stop(self):
        self.is_running = False
        if self._sock:
            try:
                self._sock.close()
            except:
                pass
            self._sock = None

    def get_server(self):
        with self._lock:
            return self.server_addr


class DiscoveryServer:
    """UDP 发现响应服务端 - 在后台线程运行"""

    def __init__(self, device_name="Server"):
        self._sock = None
        self._running = False
        self._thread = None
        self.device_name = device_name

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._listen, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except:
                pass
            self._sock = None

    def _listen(self):
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._sock.settimeout(1.0)
            self._sock.bind(('', DISCOVERY_PORT))

            while self._running:
                try:
                    data, addr = self._sock.recvfrom(1024)
                    msg = json.loads(data.decode())
                    if msg.get('type') == MSG_DISCOVERY_REQ:
                        resp = json.dumps({
                            'type': MSG_DISCOVERY_RESP,
                            'device_name': self.device_name,
                            'timestamp': time.time()
                        })
                        self._sock.sendto(resp.encode(), addr)
                except socket.timeout:
                    continue
                except Exception:
                    if self._running:
                        time.sleep(0.1)
        except Exception:
            pass


class GameServer:
    """游戏服务器 - 处理 TCP 游戏通信"""

    def __init__(self, device_name="Server", on_event=None):
        self.device_name = device_name
        self.on_event = on_event or (lambda e, d: None)
        self._server_sock = None
        self._running = False
        self._clients = {}  # client_id -> (socket, addr, name)
        self._client_id_counter = 0
        self._lock = threading.Lock()
        self._discovery = DiscoveryServer(device_name)
        self._accept_list = set()  # 允许参与的客户端ID集合
        self._players = {}  # participant_id -> client_id
        self._secret = None
        self._game_active = False
        self._winner = None
        self._participant_client_ids = set()  # 实际参与游戏的client id
        self._client_guess_counts = {}  # client_id -> int（每个客户端本局猜测次数）

    @property
    def client_list(self):
        with self._lock:
            return {cid: info[2] for cid, info in self._clients.items()}

    def start(self):
        """启动服务器"""
        self._discovery.start()
        self._running = True
        self._server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._server_sock.bind(('', GAME_PORT))
        self._server_sock.listen(10)
        self._server_sock.settimeout(1.0)

        self.on_event('server_started', {'device_name': self.device_name})

        # 接受客户端连接
        accept_thread = threading.Thread(target=self._accept_loop, daemon=True)
        accept_thread.start()
        return True

    def stop(self):
        """停止服务器"""
        self._running = False
        self._discovery.stop()
        if self._server_sock:
            try:
                self._server_sock.close()
            except:
                pass
        with self._lock:
            for cid in list(self._clients.keys()):
                self._disconnect_client(cid)

    def _accept_loop(self):
        while self._running:
            try:
                sock, addr = self._server_sock.accept()
                client_thread = threading.Thread(
                    target=self._handle_client,
                    args=(sock, addr),
                    daemon=True
                )
                client_thread.start()
            except socket.timeout:
                continue
            except Exception:
                if self._running:
                    time.sleep(0.1)

    def _handle_client(self, sock, addr):
        buffer = ""
        cid = None
        try:
            sock.settimeout(30.0)
            # 等待 HELLO 消息
            while self._running:
                data = sock.recv(4096)
                if not data:
                    break
                buffer += data.decode('utf-8', errors='replace')
                while '\n' in buffer:
                    line, buffer = buffer.split('\n', 1)
                    if not line.strip():
                        continue
                    msg = json.loads(line)
                    if msg.get('type') == MSG_HELLO:
                        with self._lock:
                            self._client_id_counter += 1
                            cid = self._client_id_counter
                            name = msg.get('name', f'玩家{cid}')
                            self._clients[cid] = (sock, addr, name)
                        self._send_to(sock, {
                            'type': MSG_HELLO_ACK,
                            'client_id': cid,
                            'server_name': self.device_name
                        })
                        self.on_event('client_joined', {
                            'client_id': cid,
                            'name': name,
                            'addr': addr
                        })
                        # 广播客户端列表给所有客户端
                        self._broadcast_client_list()
                        break
                if cid:
                    break

            # 处理后续消息（先处理 buffer 中在 HELLO 之后已积压的数据）
            while self._running and cid is not None:
                # 优先处理缓冲区中积压的数据
                while '\n' in buffer:
                    line, buffer = buffer.split('\n', 1)
                    if not line.strip():
                        continue
                    self._process_message(cid, json.loads(line))

                # 从 socket 读取新数据
                try:
                    data = sock.recv(4096)
                except socket.timeout:
                    continue
                except Exception:
                    break
                if not data:
                    print(f'[DEBUG _handle_client] cid={cid} empty recv (closed)')
                    break
                buffer += data.decode('utf-8', errors='replace')

        except (ConnectionResetError, BrokenPipeError, socket.timeout, json.JSONDecodeError, OSError):
            pass
        finally:
            if cid is not None:
                with self._lock:
                    self._disconnect_client(cid)
                self.on_event('client_left', {'client_id': cid})
                self._broadcast_client_list()

    def _disconnect_client(self, cid):
        if cid in self._clients:
            sock = self._clients[cid][0]
            try:
                sock.close()
            except:
                pass
            del self._clients[cid]
        self._participant_client_ids.discard(cid)
        self._accept_list.discard(cid)

    def _send_to(self, sock, msg):
        try:
            sock.sendall((json.dumps(msg) + '\n').encode())
        except:
            pass

    def _broadcast_to_clients(self, msg, exclude=None):
        with self._lock:
            for cid, (sock, _, _) in self._clients.items():
                if cid != exclude:
                    self._send_to(sock, msg)

    def _broadcast_client_list(self):
        with self._lock:
            clist = [{'client_id': cid, 'name': name}
                     for cid, (_, _, name) in self._clients.items()]
        self._broadcast_to_clients({'type': MSG_CLIENT_LIST, 'clients': clist})

    def _process_message(self, cid, msg):
        msg_type = msg.get('type')

        if msg_type == MSG_PING:
            self._send_to(self._clients[cid][0], {'type': MSG_PONG})

        elif msg_type == MSG_PLAYER_READY:
            self.on_event('player_ready', {'client_id': cid, 'name': self._clients[cid][2]})

        elif msg_type == MSG_GUESS and self._game_active and self._secret is not None:
            if cid not in self._participant_client_ids:
                self._send_to(self._clients[cid][0], {
                    'type': MSG_GUESS_RESULT,
                    'error': '您未参与此轮游戏'
                })
                return

            self._client_guess_counts[cid] = self._client_guess_counts.get(cid, 0) + 1
            guess = msg.get('guess', [])
            from game_core import check_guess, is_surprise

            try:
                dc, pc = check_guess(self._secret, guess)
                result_msg = {
                    'type': MSG_GUESS_RESULT,
                    'guess': guess,
                    'digit_correct': dc,
                    'position_correct': pc
                }
                self._send_to(self._clients[cid][0], result_msg)

                if is_surprise(dc, pc):
                    gc = self._client_guess_counts.get(cid, 0)
                    winner_name = self._clients[cid][2] if cid in self._clients else '未知'
                    self._game_active = False
                    self._winner = (cid, winner_name)
                    self.on_event('game_won', {'client_id': cid, 'name': winner_name, 'guess_count': gc})
                    self._broadcast_to_clients({
                        'type': MSG_GAME_OVER,
                        'winner_id': cid,
                        'winner_name': winner_name,
                        'guess_count': gc
                    })
            except Exception as e:
                self._send_to(self._clients[cid][0], {
                    'type': MSG_GUESS_RESULT,
                    'error': str(e)
                })

        elif msg_type == MSG_CLIENT_LEAVE:
            with self._lock:
                self._disconnect_client(cid)
            self.on_event('client_left', {'client_id': cid})
            self._broadcast_client_list()

    def set_accept_list(self, client_ids):
        """设置允许参与的客户端ID列表"""
        self._accept_list = set(client_ids)
        self._broadcast_to_clients({
            'type': MSG_ACCEPT_PLAYERS,
            'accepted_ids': client_ids
        })

    def start_game(self):
        """开始新一轮游戏"""
        from game_core import generate_secret
        self._secret = generate_secret()
        self._game_active = True
        self._winner = None

        # 确定参与者
        with self._lock:
            self._participant_client_ids = set(self._accept_list)

        self.on_event('game_started', {'secret': self._secret})
        self._broadcast_to_clients({
            'type': MSG_GAME_START,
            'accepted_ids': list(self._accept_list)
        })

    def end_game(self):
        """提前结束游戏"""
        self._game_active = False
        self._broadcast_to_clients({'type': MSG_GAME_OVER, 'forced': True})

    def transfer_server(self, new_server_cid, new_server_name):
        """转移服务器角色"""
        self._broadcast_to_clients({
            'type': MSG_SERVER_TRANSFER,
            'new_server_cid': new_server_cid,
            'new_server_name': new_server_name
        })
        return new_server_cid

    def broadcast_new_round(self):
        """广播新一轮开始"""
        self._broadcast_to_clients({'type': MSG_NEW_ROUND})


class GameClient:
    """游戏客户端 - 连接服务器"""

    def __init__(self, device_name="Player", on_event=None):
        self.device_name = device_name
        self.on_event = on_event or (lambda e, d: None)
        self.server_addr = None
        self.client_id = None
        self._sock = None
        self._running = False
        self._reader_thread = None
        self._lock = threading.Lock()
        self._buf = ""
        self.server_name = ""
        self.client_list = {}

    def discover_server(self, timeout=3.0):
        """发现网络中的服务器"""
        discovery = NetworkDiscovery()
        addr = discovery.start_discovery(timeout)
        if addr:
            self.server_addr = addr
        return addr

    def connect(self, host, port=GAME_PORT):
        """连接到服务器"""
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._sock.settimeout(10.0)
            self._sock.connect((host, port))
            self.server_addr = (host, port)

            # 发送 HELLO
            hello = json.dumps({
                'type': MSG_HELLO,
                'name': self.device_name
            }) + '\n'
            self._sock.sendall(hello.encode())

            # 等待 HELLO_ACK
            data = self._sock.recv(4096)
            msg = json.loads(data.decode().strip())
            if msg.get('type') == MSG_HELLO_ACK:
                self.client_id = msg['client_id']
                self.server_name = msg.get('server_name', 'Server')
                self.on_event('connected', {
                    'client_id': self.client_id,
                    'server_name': self.server_name
                })

            self._sock.settimeout(None)
            self._running = True
            self._reader_thread = threading.Thread(target=self._reader_loop, daemon=True)
            self._reader_thread.start()
            return True
        except (socket.timeout, ConnectionRefusedError, OSError) as e:
            self.on_event('connection_error', {'error': str(e)})
            return False

    def _reader_loop(self):
        while self._running:
            try:
                data = self._sock.recv(4096)
                if not data:
                    break
                self._buf += data.decode('utf-8', errors='replace')
                while '\n' in self._buf:
                    line, self._buf = self._buf.split('\n', 1)
                    if not line.strip():
                        continue
                    self._handle_message(json.loads(line))
            except (ConnectionResetError, BrokenPipeError, OSError):
                break
        self._running = False
        self.on_event('disconnected', {})

    def _handle_message(self, msg):
        msg_type = msg.get('type')

        if msg_type == MSG_CLIENT_LIST:
            self.client_list = {c['client_id']: c['name'] for c in msg.get('clients', [])}
            self.on_event('client_list_update', {'clients': msg.get('clients', [])})

        elif msg_type == MSG_HELLO_ACK:
            self.client_id = msg['client_id']
            self.server_name = msg.get('server_name', 'Server')

        elif msg_type == MSG_ACCEPT_PLAYERS:
            self.on_event('accept_players', {'accepted_ids': msg.get('accepted_ids', [])})

        elif msg_type == MSG_GAME_START:
            self.on_event('game_start', {'accepted_ids': msg.get('accepted_ids', [])})

        elif msg_type == MSG_GUESS_RESULT:
            self.on_event('guess_result', msg)

        elif msg_type == MSG_GAME_OVER:
            self.on_event('game_over', msg)

        elif msg_type == MSG_NEW_ROUND:
            self.on_event('new_round', {})

        elif msg_type == MSG_SERVER_TRANSFER:
            self.on_event('server_transfer', msg)

        elif msg_type == MSG_PONG:
            pass

    def send_guess(self, guess):
        """发送猜测"""
        if not self._running or self._sock is None:
            return False
        try:
            msg = json.dumps({'type': MSG_GUESS, 'guess': guess}) + '\n'
            self._sock.sendall(msg.encode())
            return True
        except:
            return False

    def send_player_ready(self):
        """发送玩家就绪"""
        if not self._running or self._sock is None:
            return False
        try:
            msg = json.dumps({'type': MSG_PLAYER_READY}) + '\n'
            self._sock.sendall(msg.encode())
            return True
        except:
            return False

    def send_leave(self):
        """发送离开通知"""
        if not self._running or self._sock is None:
            return
        try:
            msg = json.dumps({'type': MSG_CLIENT_LEAVE}) + '\n'
            self._sock.sendall(msg.encode())
        except:
            pass

    def disconnect(self):
        """断开连接"""
        self.send_leave()
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except:
                pass
            self._sock = None
