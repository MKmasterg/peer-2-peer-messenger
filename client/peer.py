import socket
import threading
import requests
import sys

# STUN Server Configuration
SERVER_URL = "http://127.0.0.1:8000"

class P2PChat:
    def __init__(self):
        self.username = ""
        self.ip = "127.0.0.1"
        self.port = 0
        self.server_socket = None
        self.running = True
        
        # Dictionary to store active connections: {username: socket}
        self.active_connections = {}
        # Reverse lookup for incoming connections where we might not know username immediately
        # stored as {socket: username}
        self.active_sockets = {}

    def start(self):
        """Initialize the application, get user details, and register."""
        print("=== P2P Chat Client ===")
        self.username = input("Enter your username: ").strip()
        
        # Determine a free port or ask user
        # 0 allows OS to pick a free port
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.bind((self.ip, 0))
        self.server_socket.listen(5)
        self.port = self.server_socket.getsockname()[1]
        
        print(f"Listening on {self.ip}:{self.port}")
        
        if self.register_with_server():
            # Start the listener thread for incoming connections
            listen_thread = threading.Thread(target=self.listen_for_peers, daemon=True)
            listen_thread.start()
            
            # Start the main loop
            self.command_loop()
        else:
            print("Failed to register. Exiting.")
            sys.exit(1)

    def register_with_server(self):
        """Register this peer with the STUN server."""
        try:
            payload = {
                "username": self.username,
                "ip": self.ip,
                "port": self.port
            }
            response = requests.post(f"{SERVER_URL}/register", json=payload)
            if response.status_code == 201:
                print(f"Successfully registered as '{self.username}'")
                return True
            else:
                print(f"Registration failed: {response.text}")
                return False
        except requests.exceptions.RequestException as e:
            print(f"Error connecting to STUN server: {e}")
            return False

    def listen_for_peers(self):
        """Background thread to accept incoming TCP connections."""
        while self.running:
            try:
                client_sock, address = self.server_socket.accept()
                print(f"\n[!] Incoming connection from {address}")
                
                # Start a thread to handle this connection's messages
                threading.Thread(target=self.handle_peer_connection, args=(client_sock,), daemon=True).start()
            except Exception as e:
                if self.running:
                    print(f"Error accepting connection: {e}")

    def handle_peer_connection(self, client_sock):
        """Receive messages from a connected peer."""
        peer_username = None
        
        try:
            # Simple handshake: First message is the username
            data = client_sock.recv(1024).decode('utf-8')
            if data.startswith("HELLO:"):
                peer_username = data.split(":")[1]
                self.active_connections[peer_username] = client_sock
                self.active_sockets[client_sock] = peer_username
                print(f"\n[+] Connected with {peer_username}")
            else:
                print("\n[!] Handshake failed with incoming connection")
                client_sock.close()
                return

            # Listen for actual messages
            while self.running:
                msg = client_sock.recv(1024).decode('utf-8')
                if not msg:
                    break # Connection closed
                print(f"\n[{peer_username}]: {msg}")
        except ConnectionResetError:
            pass # Peer disconnected
        except Exception as e:
            print(f"\n[!] Error with connection to {peer_username}: {e}")
        finally:
            print(f"\n[-] Connection lost with {peer_username}")
            self.cleanup_connection(peer_username, client_sock)

    def cleanup_connection(self, username, sock):
        """Clean up resources when a connection is closed."""
        if username and username in self.active_connections:
            del self.active_connections[username]
        if sock and sock in self.active_sockets:
            del self.active_sockets[sock]
        try:
            sock.close()
        except:
            pass

    def connect_to_peer(self, target_username):
        """Query server for peer info and establish connection."""
        if target_username == self.username:
            print("You cannot connect to yourself.")
            return

        if target_username in self.active_connections:
            print(f"Already connected to {target_username}.")
            return

        try:
            # 1. Get Peer Info
            resp = requests.get(f"{SERVER_URL}/peerinfo", params={"username": target_username})
            if resp.status_code != 200:
                print(f"Peer '{target_username}' not found on server.")
                return

            info = resp.json()
            target_ip = info['ip']
            target_port = info['port']

            # 2. Connect via TCP
            print(f"Connecting to {target_username} at {target_ip}:{target_port}...")
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.connect((target_ip, target_port))

            # 3. Send Handshake
            sock.send(f"HELLO:{self.username}".encode('utf-8'))

            # 4. Store connection
            self.active_connections[target_username] = sock
            self.active_sockets[sock] = target_username
            
            # 5. Start listening for replies
            threading.Thread(target=self.handle_peer_connection, args=(sock,), daemon=True).start()
            
        except requests.exceptions.RequestException:
            print("Error contacting STUN server.")
        except ConnectionRefusedError:
            print("Connection refused. user might be offline.")
        except Exception as e:
            print(f"Connection failed: {e}")

    def list_peers(self):
        """Fetch and display list of online peers."""
        try:
            resp = requests.get(f"{SERVER_URL}/peers")
            if resp.status_code == 200:
                peers = resp.json()
                print("\nOnline Peers:")
                for p in peers:
                    status = " (Connected)" if p in self.active_connections else ""
                    myself = " (You)" if p == self.username else ""
                    print(f"- {p}{status}{myself}")
            else:
                print("Failed to fetch peer list.")
        except:
            print("Error contacting server.")

    def command_loop(self):
        """Main user input loop."""
        help_msg = """
Available commands:
  list              - List online peers
  connect <username>- Connect to a peer
  chat <username> <msg> - Send message
  help              - Show this help
  exit              - Quit application
        """
        print(help_msg)
        
        while self.running:
            try:
                cmd_input = input("P2P> ").strip()
                if not cmd_input:
                    continue
                
                parts = cmd_input.split(" ", 2)
                command = parts[0].lower()

                if command == "list":
                    self.list_peers()
                
                elif command == "connect":
                    if len(parts) < 2:
                        print("Usage: connect <username>")
                    else:
                        self.connect_to_peer(parts[1])
                
                elif command == "chat":
                    if len(parts) < 3:
                        print("Usage: chat <username> <message>")
                    else:
                        target = parts[1]
                        msg = parts[2]
                        if target in self.active_connections:
                            try:
                                self.active_connections[target].send(msg.encode('utf-8'))
                            except Exception as e:
                                print(f"Error sending message: {e}")
                        else:
                            print(f"Not connected to {target}. Use 'connect {target}' first.")
                
                elif command == "help":
                    print(help_msg)
                
                elif command == "exit":
                    self.running = False
                    print("Exiting...")
                    # Close all sockets
                    for sock in list(self.active_connections.values()):
                        sock.close()
                    self.server_socket.close()
                    sys.exit(0)
                
                else:
                    print("Unknown command. Type 'help' for options.")
            
            except KeyboardInterrupt:
                self.running = False
                print("\nGlobal Exit...")
                break
            except Exception as e:
                print(f"Error in command loop: {e}")

if __name__ == "__main__":
    client = P2PChat()
    client.start()
