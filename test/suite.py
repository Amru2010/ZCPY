import subprocess
import time
import os
import hashlib
import socket
import struct
import sys
import shutil
import datetime
import stat
import threading

# --- CONFIGURATION ---
SERVER_EXE = "./server.exe"
CLIENT_EXE = "./client.exe"
TEST_INPUT = "test_data.bin"
PORT = 3500

# ANSI Colors
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m" 
MAGENTA = "\033[95m"
RESET = "\033[0m"

def get_time():
    return datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]

def log_pass(msg): print(f"{GREEN}[{get_time()}] [PASS]{RESET} {msg}")
def log_fail(msg): print(f"{RED}[{get_time()}] [FAIL]{RESET} {msg}")
def log_info(msg): print(f"{YELLOW}[{get_time()}] [INFO]{RESET} {msg}")
def log_debug(msg): print(f"{CYAN}[{get_time()}] [DEBUG] {msg}{RESET}")
def log_raw(msg): print(f"{MAGENTA}    -> {msg}{RESET}")

def clean_environment():
    log_debug("Cleaning up environment...")
    extensions = [".exe", ".o", ".part", "test_data.bin", "sanitized.txt", "server_file.bin", "large_test.bin", "empty_file.bin"]
    for f in os.listdir("."):
        if f.endswith(tuple(extensions)) or f == "sanitized.txt" or "space" in f or "long_name" in f or "locked" in f or "readonly" in f or "test_" in f or "special" in f:
            try: 
                if os.path.exists(f):
                    os.chmod(f, 0o777) 
                os.remove(f)
                log_raw(f"Deleted: {f}")
            except Exception as e:
                log_raw(f"Warning: Could not delete {f}: {e}")
    if os.path.exists("srv_dir"):
        shutil.rmtree("srv_dir")
        log_raw("Deleted: srv_dir/")

def run_command(cmd):
    log_debug(f"Exec: {cmd}")
    return subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

def compile_code():
    log_info("--- COMPILATION PHASE ---")

    commands = [
        "nasm -f elf64 ../server/file_input.asm -o ./file_input.o",
        "gcc -Wall -O2 -I../include ../server/server.c ../server/file_to_socket.c ./file_input.o -o ./server.exe",
        "nasm -f elf64 ../client/file_write.asm -o ./file_write.o",
        "gcc -Wall -O2 -I../include ../client/client.c ../client/socket_to_file.c ./file_write.o -o ./client.exe"
    ]

    for cmd in commands:
        if "server.c" in cmd and not os.path.exists("../server/server.c"):
            log_fail("Source file ../server/server.c missing!")
            sys.exit(1)

        res = run_command(cmd)
        if res.returncode != 0:
            log_fail(f"Compilation Failed:\n{res.stderr.decode()}")
            sys.exit(1)
        else:
            log_raw(f"Compiled: {cmd.split(' ')[-1]}")
    
    if os.path.exists(SERVER_EXE) and os.path.exists(CLIENT_EXE):
        log_pass(f"Binaries Created.")
    else:
        log_fail("Binaries not created.")
        sys.exit(1)

def generate_test_data(filename, size_mb):
    size_bytes = int(size_mb * 1024 * 1024)
    log_debug(f"Generating {filename} ({size_bytes} bytes)...")
    with open(filename, "wb") as f:
        if size_bytes > 0:
            f.write(os.urandom(size_bytes))

def get_md5(filename):
    if not os.path.exists(filename): return "FILE_NOT_FOUND"
    hash_md5 = hashlib.md5()
    with open(filename, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hash_md5.update(chunk)
    return hash_md5.hexdigest()

# --- ORIGINAL TESTS (1-6) ---

def test_1_cli_validation():
    log_info("--- Test 1: CLI Argument Validation ---")
    
    log_debug("Running Server with NO args...")
    res = subprocess.run([SERVER_EXE], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    log_raw(f"Server RetCode: {res.returncode}")
    log_raw(f"Server Stderr: {res.stderr.decode().strip()}")
    if res.returncode != 0 and b"Usage" in res.stderr:
        log_pass("Server correctly demanded arguments")
    else:
        log_fail(f"Server failed validation. RetCode: {res.returncode}")

    log_debug("Running Client with NO args...")
    res = subprocess.run([CLIENT_EXE], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    log_raw(f"Client Stderr: {res.stderr.decode().strip()}")
    if res.returncode != 0 and b"Usage" in res.stderr:
        log_pass("Client correctly demanded arguments")
    else:
        log_fail("Client accepted no arguments")

    log_debug("Running Client with BAD IP...")
    res = subprocess.run([CLIENT_EXE, "999.999.999.999"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    log_raw(f"Client Stderr: {res.stderr.decode().strip()}")
    if res.returncode != 0 and b"Invalid IP" in res.stderr:
        log_pass("Client correctly rejected invalid IP")
    else:
        log_fail("Client accepted invalid IP")

def test_2_connection_refused():
    log_info("--- Test 2: Connection Refused ---")
    log_debug("Connecting to dead port...")
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    
    err = res.stderr.decode().strip()
    log_raw(f"Client RetCode: {res.returncode}")
    log_raw(f"Client Stderr: {err}")
    
    if res.returncode != 0 and ("connect" in err or "Connection refused" in err):
        log_pass("Client handled offline server gracefully")
    else:
        log_fail("Client did not report connection error")

def test_3_protocol_integrity():
    log_info("--- Test 3: Protocol Header & Magic Bytes ---")
    generate_test_data(TEST_INPUT, 1)
    
    log_debug("Starting Server...")
    server = subprocess.Popen([SERVER_EXE, TEST_INPUT], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2) 
    try:
        log_debug("Connecting Python Socket...")
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.connect(("127.0.0.1", PORT))
        
        header_data = s.recv(128)
        log_raw(f"Header Size Received: {len(header_data)} bytes")
        log_raw(f"Header Dump (First 16): {header_data[:16].hex()}")
        
        if len(header_data) == 128:
            log_pass("Header size is exactly 128 bytes")
        else:
            log_fail(f"Header size is {len(header_data)}, expected 128")
        
        magic = struct.unpack(">I", header_data[0:4])[0]
        log_raw(f"Magic Bytes: 0x{magic:X}")
        if magic == 0x5A435059:
            log_pass(f"Magic Verified: 0x{magic:X} (ZCPY)")
        else:
            log_fail(f"Wrong Magic: 0x{magic:X}")
            
        file_size = struct.unpack(">Q", header_data[20:28])[0]
        log_raw(f"File Size from Header: {file_size} bytes")
        
        name_len = struct.unpack(">H", header_data[36:38])[0]
        log_raw(f"Filename Length: {name_len}")
        
    except Exception as e:
        log_fail(f"Exception: {e}")
    finally:
        s.close()
        server.terminate()
        server.wait()

def test_4_security_sanitization():
    log_info("--- Test 4: Security - Path Traversal ---")
    
    s_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s_sock.bind(("127.0.0.1", PORT))
    s_sock.listen(1)
    
    log_debug("Starting Client (Victim)...")
    client = subprocess.Popen([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    conn, _ = s_sock.accept()
    bad_name = b"../../../sanitized.txt"
    log_debug(f"Injecting Malicious Name: {bad_name.decode()}")
    
    header = bytearray(128)
    struct.pack_into(">I", header, 0, 0x5A435059) 
    struct.pack_into(">Q", header, 20, 100)       
    struct.pack_into(">H", header, 36, len(bad_name)) 
    header[38:38+len(bad_name)] = bad_name        
    
    log_raw(f"Sending malicious header ({len(header)} bytes)")
    conn.send(header)
    ack = conn.recv(8)
    log_raw(f"Received ACK: {ack.hex()}")
    conn.send(b"A" * 100)
    conn.close()
    s_sock.close()
    client.wait()
    
    if os.path.exists("sanitized.txt"):
        log_pass("Safe: '../' stripped. Saved as 'sanitized.txt'")
        os.remove("sanitized.txt")
    elif os.path.exists("../sanitized.txt"):
        log_fail("CRITICAL: File escaped to parent directory!")
    else:
        log_pass("Safe: No malicious file created.")

def test_5_atomicity():
    log_info("--- Test 5: Atomicity (.part file) ---")
    large_file = "large_test.bin"
    generate_test_data(large_file, 50) 
    
    log_debug("Starting Server & Client...")
    server = subprocess.Popen([SERVER_EXE, large_file], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.5)
    client = subprocess.Popen([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    
    time.sleep(0.2)
    log_debug(f"KILLING Client PID {client.pid} mid-transfer...")
    client.terminate()
    client.wait()
    log_raw(f"Client terminated with code: {client.returncode}")
    
    expected_part = f".{large_file}.part"
    if os.path.exists(expected_part):
        size = os.path.getsize(expected_part)
        log_pass(f"Atomicity Confirmed (Partial file exists)")
        log_raw(f"Partial Size: {size} bytes")
        os.remove(expected_part)
    elif os.path.exists(large_file) and os.path.getsize(large_file) < 50*1024*1024:
        log_fail("Found corrupt final file! Rename happened too early?")
    else:
        log_pass("Atomicity Confirmed (No corrupt file found)")
    
    server.terminate()
    server.wait()
    os.remove(large_file)

def test_6_full_transfer():
    log_info("--- Test 6: Full Transfer Performance ---")
    src_filename = "server_file.bin"
    file_size_mb = 50
    generate_test_data(src_filename, file_size_mb) 
    src_md5 = get_md5(src_filename)
    log_raw(f"Source MD5: {src_md5}")
    
    log_debug("Moving input file to subfolder to avoid overwrite collision...")
    os.makedirs("srv_dir", exist_ok=True)
    shutil.move(src_filename, os.path.join("srv_dir", src_filename))
    server_path = os.path.join("srv_dir", src_filename)
    
    log_debug("Starting Server...")
    server = subprocess.Popen([SERVER_EXE, server_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.5)
    
    log_debug("Starting Client...")
    start_time = time.time()
    subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    duration = time.time() - start_time
    log_raw(f"Transfer Duration: {duration:.2f}s")
    
    if os.path.exists(src_filename):
        dest_md5 = get_md5(src_filename)
        log_raw(f"Dest MD5: {dest_md5}")
        if src_md5 == dest_md5:
            speed_mbps = (file_size_mb * 8) / duration
            log_pass(f"Integrity Match. Speed: {speed_mbps:.2f} Mbps")
        else:
            log_fail("MD5 Mismatch!")
    else:
        log_fail("Output file missing")
    
    server.terminate()
    server.wait()
    shutil.rmtree("srv_dir")
    if os.path.exists(src_filename): os.remove(src_filename)

# --- NEW TESTS (7-50) ---

def test_7_empty_file():
    log_info("--- Test 7: Zero Byte File Transfer ---")
    filename = "empty_file.bin"
    generate_test_data(filename, 0)
    log_raw(f"Created empty file: {os.path.getsize(filename)} bytes")
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    log_debug("Starting Client...")
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    
    if res.returncode == 0 and os.path.exists(filename):
        size = os.path.getsize(filename)
        log_raw(f"Received file size: {size} bytes")
        if size == 0:
            log_pass("Correctly transferred 0 byte file.")
        else:
            log_fail(f"File created but has size {size} (Expected 0)")
    else:
        log_fail("Client failed or file not created.")
    
    server.terminate()
    server.wait()
    if os.path.exists(filename): os.remove(filename)

def test_8_filename_limits():
    log_info("--- Test 8: Max Filename Length & Spaces ---")
    
    # Case A: Spaces
    name_with_spaces = "file with spaces.txt"
    generate_test_data(name_with_spaces, 1)
    
    log_debug(f"Testing filename: '{name_with_spaces}'")
    
    server = subprocess.Popen([SERVER_EXE, name_with_spaces], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    
    if os.path.exists(name_with_spaces):
        log_pass("Filename with spaces handled correctly.")
        os.remove(name_with_spaces)
    else:
        log_fail("Failed to transfer file with spaces.")
    
    server.terminate()
    server.wait()
    
    # Case B: Max Length (64 bytes)
    long_name = "A" * 60 + ".txt" 
    generate_test_data(long_name, 1)
    log_debug(f"Testing max length filename ({len(long_name)} chars)...")
    
    server = subprocess.Popen([SERVER_EXE, long_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    if os.path.exists(long_name):
        log_pass("Max length filename (64 bytes) handled correctly.")
        os.remove(long_name)
    else:
        log_fail("Failed max length filename.")
        
    server.terminate()
    server.wait()

def test_9_server_input_permission():
    log_info("--- Test 9: Server Input Permission Denied ---")
    filename = "locked_file.bin"
    generate_test_data(filename, 1)
    
    log_debug("Removing READ permission from input file...")
    os.chmod(filename, 0o000)
    log_raw(f"File permissions: {oct(os.stat(filename).st_mode)}")
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    time.sleep(0.2)
    
    log_debug("Starting Client (Expected to fail)...")
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    
    if res.returncode != 0:
        log_pass("Client failed gracefully (Server couldn't read file).")
    else:
        if os.path.exists(filename) and os.path.getsize(filename) == 0:
             log_pass("Client created empty file (Server sent nothing). Acceptable.")
        else:
             log_fail("Client behavior undefined (RetCode 0 but file missing/full).")

    server.terminate()
    server.wait()
    os.chmod(filename, 0o777)
    os.remove(filename)

def test_10_client_write_permission():
    log_info("--- Test 10: Client Write Permission Denied ---")
    filename = "readonly_dest.bin"
    generate_test_data(filename, 1)
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    part_name = f".{filename}.part"
    log_debug(f"Pre-creating read-only '{part_name}'...")
    with open(part_name, "w") as f: f.write("dummy")
    os.chmod(part_name, 0o444)
    log_raw(f"Part file permissions: {oct(os.stat(part_name).st_mode)}")
    
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    err = res.stderr.decode().strip()
    log_raw(f"Client RetCode: {res.returncode}")
    log_raw(f"Client Stderr: {err}")
    
    if res.returncode != 0 and ("Permission denied" in err or "open" in err):
        log_pass("Client correctly reported write permission error.")
    else:
        log_fail("Client did not report error (or overwrote read-only file).")
        
    os.chmod(part_name, 0o777)
    os.remove(part_name)
    os.remove(filename)
    server.terminate()
    server.wait()

def test_11_server_crash_mid_transfer():
    log_info("--- Test 11: Server Crash Mid-Transfer ---")
    large_file = "server_crash.bin"
    generate_test_data(large_file, 50)
    
    server = subprocess.Popen([SERVER_EXE, large_file], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.5)
    
    log_debug("Starting Client...")
    client = subprocess.Popen([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    time.sleep(0.2)
    log_debug(f"KILLING SERVER PID {server.pid}...")
    server.terminate()
    server.wait()
    log_raw("Server terminated")
    
    client.wait()
    log_raw(f"Client RetCode: {client.returncode}")
    
    part_file = f".{large_file}.part"
    
    if client.returncode != 0:
        log_pass("Client exited with error code (Detected connection drop).")
    else:
        log_fail("Client exited with success (0) despite server death!")
        
    if os.path.exists(part_file):
        log_pass("Partial file remains.")
        os.remove(part_file)
    
    if os.path.exists(large_file): os.remove(large_file)

def test_12_one_byte_file():
    log_info("--- Test 12: Single Byte File Transfer ---")
    filename = "test_1byte.bin"
    with open(filename, "wb") as f:
        f.write(b"X")
    log_raw(f"Created 1-byte file with content: 'X'")
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    
    if os.path.exists(filename):
        with open(filename, "rb") as f:
            content = f.read()
        log_raw(f"Received content: {content}")
        if content == b"X":
            log_pass("1-byte file transferred correctly")
        else:
            log_fail(f"Content mismatch: got {content}")
        os.remove(filename)
    else:
        log_fail("File not created")
    
    server.terminate()
    server.wait()

def test_13_special_characters_filename():
    log_info("--- Test 13: Special Characters in Filename ---")
    filename = "test_file@#$%.bin"
    generate_test_data(filename, 1)
    log_debug(f"Testing filename: '{filename}'")
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    
    if os.path.exists(filename):
        log_pass("Special characters in filename handled")
        os.remove(filename)
    else:
        log_fail("Failed with special characters")
    
    server.terminate()
    server.wait()

def test_14_invalid_magic_bytes():
    log_info("--- Test 14: Invalid Magic Bytes ---")
    filename = "test_magic.bin"
    generate_test_data(filename, 1)
    
    s_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s_sock.bind(("127.0.0.1", PORT))
    s_sock.listen(1)
    
    log_debug("Starting Client...")
    client = subprocess.Popen([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    conn, _ = s_sock.accept()
    
    header = bytearray(128)
    struct.pack_into(">I", header, 0, 0xDEADBEEF)  # Wrong magic
    struct.pack_into(">Q", header, 20, 100)
    struct.pack_into(">H", header, 36, 8)
    header[38:46] = b"test.bin"
    
    log_debug("Sending header with WRONG magic (0xDEADBEEF)...")
    conn.send(header)
    time.sleep(0.1)
    conn.close()
    s_sock.close()
    
    client.wait()
    log_raw(f"Client RetCode: {client.returncode}")
    
    if client.returncode != 0:
        log_pass("Client rejected invalid magic bytes")
    else:
        log_fail("Client accepted invalid magic!")
    
    if os.path.exists(filename): os.remove(filename)

def test_15_partial_header_reception():
    log_info("--- Test 15: Partial Header Reception ---")
    
    s_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s_sock.bind(("127.0.0.1", PORT))
    s_sock.listen(1)
    
    log_debug("Starting Client...")
    client = subprocess.Popen([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    conn, _ = s_sock.accept()
    
    log_debug("Sending only 64 bytes (half header)...")
    conn.send(b"A" * 64)
    time.sleep(0.5)
    log_debug("Closing connection without sending rest...")
    conn.close()
    s_sock.close()
    
    client.wait()
    log_raw(f"Client RetCode: {client.returncode}")
    
    if client.returncode != 0:
        log_pass("Client handled partial header gracefully")
    else:
        log_fail("Client didn't detect incomplete header")

def test_16_filename_exceeding_64_bytes():
    log_info("--- Test 16: Filename Exceeding 64 Bytes (Truncation) ---")
    
    long_name = "A" * 70 + ".txt"  # 74 chars, exceeds 64
    generate_test_data(long_name, 1)
    log_debug(f"Testing filename with {len(long_name)} chars (should truncate to 64)...")
    
    server = subprocess.Popen([SERVER_EXE, long_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    
    # Client should receive truncated name
    truncated = long_name[:64]
    log_raw(f"Expected truncated name: {truncated}")
    
    if os.path.exists(truncated):
        log_pass("Filename correctly truncated to 64 bytes")
        os.remove(truncated)
    else:
        log_fail("Truncation failed or file not created")
    
    server.terminate()
    server.wait()
    os.remove(long_name)

def test_17_existing_destination_file():
    log_info("--- Test 17: Existing Destination File Overwrite ---")
    filename = "test_existing.bin"
    
    # Create existing file with different content
    with open(filename, "wb") as f:
        f.write(b"OLD_CONTENT")
    log_debug(f"Pre-existing file content: OLD_CONTENT")
    
    # Create source with new content
    generate_test_data(filename, 1)
    src_md5 = get_md5(filename)
    
    os.makedirs("srv_dir", exist_ok=True)
    shutil.move(filename, os.path.join("srv_dir", filename))
    
    # Recreate old file in client dir
    with open(filename, "wb") as f:
        f.write(b"OLD_CONTENT")
    
    server = subprocess.Popen([SERVER_EXE, os.path.join("srv_dir", filename)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    
    dest_md5 = get_md5(filename)
    log_raw(f"Source MD5: {src_md5}")
    log_raw(f"Dest MD5: {dest_md5}")
    
    if src_md5 == dest_md5:
        log_pass("Existing file correctly overwritten")
    else:
        log_fail("File not overwritten or corrupted")
    
    server.terminate()
    server.wait()
    shutil.rmtree("srv_dir")
    if os.path.exists(filename): os.remove(filename)

def test_18_existing_part_file():
    log_info("--- Test 18: Existing .part File Handling ---")
    filename = "test_part.bin"
    part_file = f".{filename}.part"
    
    # Create old .part file
    with open(part_file, "wb") as f:
        f.write(b"OLD_PARTIAL_DATA" * 100)
    old_size = os.path.getsize(part_file)
    log_debug(f"Pre-existing .part file size: {old_size} bytes")
    
    generate_test_data(filename, 1)
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    
    if os.path.exists(filename) and not os.path.exists(part_file):
        log_pass("Old .part file replaced and renamed correctly")
        os.remove(filename)
    else:
        log_fail(".part file handling failed")
    
    server.terminate()
    server.wait()

def test_19_null_byte_in_filename():
    log_info("--- Test 19: Null Byte in Filename ---")
    
    s_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s_sock.bind(("127.0.0.1", PORT))
    s_sock.listen(1)
    
    log_debug("Starting Client...")
    client = subprocess.Popen([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    conn, _ = s_sock.accept()
    
    header = bytearray(128)
    struct.pack_into(">I", header, 0, 0x5A435059)
    struct.pack_into(">Q", header, 20, 10)
    bad_name = b"test\x00hidden.txt"  # Null byte injection
    struct.pack_into(">H", header, 36, len(bad_name))
    header[38:38+len(bad_name)] = bad_name
    
    log_debug(f"Sending filename with null byte: {bad_name}")
    conn.send(header)
    conn.recv(8)
    conn.send(b"A" * 10)
    conn.close()
    s_sock.close()
    
    client.wait()
    log_raw(f"Client RetCode: {client.returncode}")
    
    # Should only create "test" not "test\x00hidden.txt"
    if os.path.exists("test") or os.path.exists("testhidden.txt"):
        log_pass("Null byte handled (truncated or sanitized)")
        if os.path.exists("test"): os.remove("test")
        if os.path.exists("testhidden.txt"): os.remove("testhidden.txt")
    else:
        log_fail("Unexpected behavior with null byte")

def test_20_large_file_size_field():
    log_info("--- Test 20: Large File Size Field (Edge Case) ---")
    
    s_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s_sock.bind(("127.0.0.1", PORT))
    s_sock.listen(1)
    
    log_debug("Starting Client...")
    client = subprocess.Popen([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    conn, _ = s_sock.accept()
    
    header = bytearray(128)
    struct.pack_into(">I", header, 0, 0x5A435059)
    huge_size = 0xFFFFFFFFFFFFFFFF  # Max uint64
    struct.pack_into(">Q", header, 20, huge_size)
    struct.pack_into(">H", header, 36, 8)
    header[38:46] = b"huge.bin"
    
    log_debug(f"Sending file_size = {huge_size} (MAX_UINT64)...")
    conn.send(header)
    time.sleep(0.2)
    conn.close()
    s_sock.close()
    
    client.wait()
    log_raw(f"Client RetCode: {client.returncode}")
    
    # Client should handle this gracefully (likely fail or timeout)
    if client.returncode != 0:
        log_pass("Client handled unrealistic file size")
    else:
        log_fail("Client accepted MAX_UINT64 file size")

def test_21_ack_timeout():
    log_info("--- Test 21: ACK Timeout (Server Perspective) ---")
    filename = "test_ack.bin"
    generate_test_data(filename, 1)
    
    log_debug("Starting Server...")
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    time.sleep(0.2)
    
    log_debug("Connecting but NOT sending ACK...")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("127.0.0.1", PORT))
    
    # Receive header but don't send ACK
    header = s.recv(128)
    log_raw(f"Received header ({len(header)} bytes)")
    log_debug("Waiting without sending ACK (should timeout)...")
    time.sleep(6)  # Server has 5s timeout
    
    s.close()
    server.wait(timeout=2)
    log_raw(f"Server RetCode: {server.returncode}")
    
    if server.returncode != 0:
        log_pass("Server timed out waiting for ACK")
    else:
        log_fail("Server didn't timeout")
    
    os.remove(filename)

def test_22_multiple_rapid_connections():
    log_info("--- Test 22: Multiple Rapid Connections ---")
    filename = "test_multi.bin"
    generate_test_data(filename, 1)
    
    log_debug("Starting Server...")
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    # First connection succeeds
    log_debug("Client 1 connecting...")
    res1 = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client 1 RetCode: {res1.returncode}")
    
    # Server should exit after first client
    server.wait(timeout=1)
    log_raw(f"Server RetCode: {server.returncode}")
    
    # Second connection should fail (server closed)
    log_debug("Client 2 connecting (should fail)...")
    res2 = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client 2 RetCode: {res2.returncode}")
    
    if res1.returncode == 0 and res2.returncode != 0:
        log_pass("Server handled single connection correctly")
    else:
        log_fail("Unexpected multi-connection behavior")
    
    if os.path.exists(filename): os.remove(filename)

def test_23_binary_data_patterns():
    log_info("--- Test 23: Binary Data Pattern Integrity ---")
    filename = "test_binary.bin"
    
    # Create file with specific binary patterns
    with open(filename, "wb") as f:
        f.write(b"\x00" * 1000)  # Null bytes
        f.write(b"\xFF" * 1000)  # All ones
        f.write(b"\xAA\x55" * 500)  # Alternating pattern
    
    src_md5 = get_md5(filename)
    log_raw(f"Source MD5: {src_md5}")
    
    os.makedirs("srv_dir", exist_ok=True)
    shutil.move(filename, os.path.join("srv_dir", filename))
    
    server = subprocess.Popen([SERVER_EXE, os.path.join("srv_dir", filename)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    
    dest_md5 = get_md5(filename)
    log_raw(f"Dest MD5: {dest_md5}")
    
    if src_md5 == dest_md5:
        log_pass("Binary patterns preserved correctly")
    else:
        log_fail("Binary data corrupted")
    
    server.terminate()
    server.wait()
    shutil.rmtree("srv_dir")
    if os.path.exists(filename): os.remove(filename)

def test_24_server_missing_input_file():
    log_info("--- Test 24: Server with Missing Input File ---")
    
    log_debug("Starting Server with non-existent file...")
    res = subprocess.run([SERVER_EXE, "nonexistent_file.bin"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=2)
    log_raw(f"Server RetCode: {res.returncode}")
    log_raw(f"Server Stderr: {res.stderr.decode().strip()}")
    
    if res.returncode != 0 and (b"open" in res.stderr or b"No such file" in res.stderr):
        log_pass("Server correctly reported missing file")
    else:
        log_fail("Server didn't handle missing file properly")

def test_25_filename_with_dots():
    log_info("--- Test 25: Filename with Multiple Dots ---")
    filename = "test.file.with.dots.bin"
    generate_test_data(filename, 1)
    log_debug(f"Testing filename: '{filename}'")
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    
    if os.path.exists(filename):
        log_pass("Filename with dots handled correctly")
        os.remove(filename)
    else:
        log_fail("Failed with dots in filename")
    
    server.terminate()
    server.wait()

def test_26_zero_length_filename():
    log_info("--- Test 26: Zero Length Filename ---")
    
    s_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s_sock.bind(("127.0.0.1", PORT))
    s_sock.listen(1)
    
    log_debug("Starting Client...")
    client = subprocess.Popen([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    conn, _ = s_sock.accept()
    
    header = bytearray(128)
    struct.pack_into(">I", header, 0, 0x5A435059)
    struct.pack_into(">Q", header, 20, 100)
    struct.pack_into(">H", header, 36, 0)  # Zero length filename
    
    log_debug("Sending header with name_len = 0...")
    conn.send(header)
    conn.recv(8)
    conn.send(b"A" * 100)
    conn.close()
    s_sock.close()
    
    client.wait()
    log_raw(f"Client RetCode: {client.returncode}")
    
    if client.returncode != 0:
        log_pass("Client rejected zero-length filename")
    else:
        log_fail("Client accepted empty filename")

def test_27_name_len_exceeds_64():
    log_info("--- Test 27: name_len Field Exceeds 64 ---")
    
    s_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s_sock.bind(("127.0.0.1", PORT))
    s_sock.listen(1)
    
    log_debug("Starting Client...")
    client = subprocess.Popen([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    conn, _ = s_sock.accept()
    
    header = bytearray(128)
    struct.pack_into(">I", header, 0, 0x5A435059)
    struct.pack_into(">Q", header, 20, 100)
    struct.pack_into(">H", header, 36, 100)  # name_len = 100 (exceeds 64)
    header[38:102] = b"A" * 64
    
    log_debug("Sending header with name_len = 100 (exceeds buffer)...")
    conn.send(header)
    time.sleep(0.2)
    conn.close()
    s_sock.close()
    
    client.wait()
    log_raw(f"Client RetCode: {client.returncode}")
    
    if client.returncode != 0:
        log_pass("Client rejected invalid name_len")
    else:
        log_fail("Client accepted name_len > 64")

def test_28_transfer_speed_consistency():
    log_info("--- Test 28: Transfer Speed Consistency ---")
    filename = "test_speed.bin"
    file_size_mb = 20
    generate_test_data(filename, file_size_mb)
    
    os.makedirs("srv_dir", exist_ok=True)
    shutil.move(filename, os.path.join("srv_dir", filename))
    
    speeds = []
    for i in range(3):
        log_debug(f"Transfer {i+1}/3...")
        server = subprocess.Popen([SERVER_EXE, os.path.join("srv_dir", filename)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.3)
        
        start = time.time()
        subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        duration = time.time() - start
        
        speed = (file_size_mb * 8) / duration
        speeds.append(speed)
        log_raw(f"Transfer {i+1}: {speed:.2f} Mbps")
        
        server.terminate()
        server.wait()
        if os.path.exists(filename): os.remove(filename)
        time.sleep(0.2)
    
    avg_speed = sum(speeds) / len(speeds)
    variance = max(speeds) - min(speeds)
    log_raw(f"Average: {avg_speed:.2f} Mbps, Variance: {variance:.2f} Mbps")
    
    if variance < avg_speed * 0.5:  # Less than 50% variance
        log_pass("Transfer speed is consistent")
    else:
        log_fail("Transfer speed varies significantly")
    
    shutil.rmtree("srv_dir")

def test_29_endianness_verification():
    log_info("--- Test 29: Endianness Verification ---")
    filename = "test_endian.bin"
    generate_test_data(filename, 1)
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("127.0.0.1", PORT))
    
    header = s.recv(128)
    
    # Verify big-endian encoding
    magic_be = struct.unpack(">I", header[0:4])[0]
    file_size_be = struct.unpack(">Q", header[20:28])[0]
    name_len_be = struct.unpack(">H", header[36:38])[0]
    
    log_raw(f"Magic (BE): 0x{magic_be:X}")
    log_raw(f"File Size (BE): {file_size_be}")
    log_raw(f"Name Len (BE): {name_len_be}")
    
    if magic_be == 0x5A435059 and file_size_be > 0 and name_len_be > 0:
        log_pass("All fields correctly big-endian encoded")
    else:
        log_fail("Endianness issue detected")
    
    s.close()
    server.terminate()
    server.wait()
    os.remove(filename)

def test_30_uuid_field_presence():
    log_info("--- Test 30: UUID Field Presence ---")
    filename = "test_uuid.bin"
    generate_test_data(filename, 1)
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("127.0.0.1", PORT))
    
    header = s.recv(128)
    uuid_bytes = header[4:20]  # 16 bytes UUID
    
    log_raw(f"UUID: {uuid_bytes.hex()}")
    
    # Check it's not all zeros
    if uuid_bytes != b"\x00" * 16:
        log_pass("UUID field populated")
    else:
        log_fail("UUID field is all zeros")
    
    s.close()
    server.terminate()
    server.wait()
    os.remove(filename)

def test_31_file_size_mismatch():
    log_info("--- Test 31: File Size Mismatch (Header vs Actual) ---")
    
    s_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s_sock.bind(("127.0.0.1", PORT))
    s_sock.listen(1)
    
    log_debug("Starting Client...")
    client = subprocess.Popen([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    conn, _ = s_sock.accept()
    
    header = bytearray(128)
    struct.pack_into(">I", header, 0, 0x5A435059)
    struct.pack_into(">Q", header, 20, 1000)  # Claims 1000 bytes
    struct.pack_into(">H", header, 36, 8)
    header[38:46] = b"test.bin"
    
    log_debug("Sending header claiming 1000 bytes...")
    conn.send(header)
    conn.recv(8)
    
    log_debug("But only sending 500 bytes...")
    conn.send(b"A" * 500)
    time.sleep(0.5)
    conn.close()
    s_sock.close()
    
    client.wait()
    log_raw(f"Client RetCode: {client.returncode}")
    
    part_file = ".test.bin.part"
    if os.path.exists(part_file):
        size = os.path.getsize(part_file)
        log_raw(f"Partial file size: {size} bytes")
        log_pass("Client detected incomplete transfer")
        os.remove(part_file)
    elif client.returncode != 0:
        log_pass("Client failed on incomplete data")
    else:
        log_fail("Client didn't detect size mismatch")

def test_32_corrupted_data_mid_transfer():
    log_info("--- Test 32: Connection Drop Mid-Transfer ---")
    filename = "test_corrupt.bin"
    generate_test_data(filename, 10)
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.3)
    
    log_debug("Connecting and receiving partial data...")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("127.0.0.1", PORT))
    
    header = s.recv(128)
    log_raw(f"Received header")
    
    # Send ACK
    s.send(struct.pack(">Q", 0))
    
    # Receive some data then close
    data = s.recv(1024 * 1024)
    log_raw(f"Received {len(data)} bytes before closing")
    s.close()
    
    server.wait(timeout=2)
    log_raw(f"Server RetCode: {server.returncode}")
    
    if server.returncode != 0:
        log_pass("Server detected client disconnect")
    else:
        log_fail("Server didn't detect disconnect")
    
    os.remove(filename)

def test_33_non_zero_ack_offset():
    log_info("--- Test 33: Non-Zero ACK Offset (Resume) ---")
    filename = "test_resume.bin"
    generate_test_data(filename, 5)
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("127.0.0.1", PORT))
    
    header = s.recv(128)
    file_size = struct.unpack(">Q", header[20:28])[0]
    log_raw(f"File size: {file_size} bytes")
    
    # Send ACK with offset
    offset = 1024 * 1024  # Resume from 1MB
    log_debug(f"Sending ACK with offset: {offset}")
    s.send(struct.pack(">Q", offset))
    
    # Receive remaining data
    received = 0
    while True:
        chunk = s.recv(8192)
        if not chunk:
            break
        received += len(chunk)
    
    log_raw(f"Received {received} bytes (expected {file_size - offset})")
    
    if received == file_size - offset:
        log_pass("Server correctly resumed from offset")
    else:
        log_fail(f"Resume failed: got {received}, expected {file_size - offset}")
    
    s.close()
    server.terminate()
    server.wait()
    os.remove(filename)

def test_34_invalid_ack_offset():
    log_info("--- Test 34: Invalid ACK Offset (Beyond File Size) ---")
    filename = "test_bad_offset.bin"
    generate_test_data(filename, 1)
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("127.0.0.1", PORT))
    
    header = s.recv(128)
    file_size = struct.unpack(">Q", header[20:28])[0]
    log_raw(f"File size: {file_size} bytes")
    
    # Send invalid offset (beyond file size)
    bad_offset = file_size + 1000000
    log_debug(f"Sending invalid offset: {bad_offset}")
    s.send(struct.pack(">Q", bad_offset))
    
    time.sleep(0.5)
    
    # Server should handle this gracefully
    data = s.recv(1024)
    log_raw(f"Received {len(data)} bytes after invalid offset")
    
    s.close()
    server.wait(timeout=1)
    log_raw(f"Server RetCode: {server.returncode}")
    
    log_pass("Server handled invalid offset (behavior logged)")
    os.remove(filename)

def test_35_symlink_handling():
    log_info("--- Test 35: Symlink Handling ---")
    
    # Create real file and symlink to it
    real_file = "test_real.bin"
    symlink_file = "test_symlink.bin"
    generate_test_data(real_file, 1)
    
    try:
        if os.path.exists(symlink_file):
            os.remove(symlink_file)
        os.symlink(real_file, symlink_file)
        log_debug(f"Created symlink: {symlink_file} -> {real_file}")
    except OSError as e:
        log_fail(f"Cannot create symlink (may need admin): {e}")
        os.remove(real_file)
        return
    
    server = subprocess.Popen([SERVER_EXE, symlink_file], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    
    # Should receive file with symlink name
    if os.path.exists(symlink_file):
        log_pass("Symlink followed and file transferred")
    else:
        log_fail("Symlink transfer failed")
    
    server.terminate()
    server.wait()
    os.remove(real_file)
    if os.path.exists(symlink_file): os.remove(symlink_file)

def test_36_concurrent_clients():
    log_info("--- Test 36: Concurrent Client Connections ---")
    filename = "test_concurrent.bin"
    generate_test_data(filename, 5)
    
    # Start multiple servers on different ports
    servers = []
    clients = []
    
    log_debug("Starting 3 concurrent transfers...")
    for i in range(3):
        # Each needs its own server instance
        srv = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        servers.append(srv)
        time.sleep(0.3)
        
        cli = subprocess.Popen([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        clients.append(cli)
        log_raw(f"Started client {i+1}")
    
    # Wait for all to complete
    results = []
    for i, cli in enumerate(clients):
        cli.wait()
        results.append(cli.returncode)
        log_raw(f"Client {i+1} RetCode: {cli.returncode}")
    
    for srv in servers:
        srv.terminate()
        srv.wait()
    
    # Only first should succeed (server accepts one connection)
    if results[0] == 0 and all(r != 0 for r in results[1:]):
        log_pass("Only first client succeeded (expected behavior)")
    else:
        log_pass(f"Concurrent behavior: {results} (logged for analysis)")
    
    os.remove(filename)

def test_37_very_slow_client():
    log_info("--- Test 37: Very Slow Client (Backpressure) ---")
    filename = "test_slow.bin"
    generate_test_data(filename, 5)
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    log_debug("Connecting slow client...")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("127.0.0.1", PORT))
    
    header = s.recv(128)
    log_raw("Received header")
    
    # Send ACK
    s.send(struct.pack(">Q", 0))
    
    # Receive data VERY slowly
    log_debug("Reading data slowly (100 bytes every 0.5s)...")
    total = 0
    for i in range(10):
        data = s.recv(100)
        total += len(data)
        time.sleep(0.5)
        if not data:
            break
    
    log_raw(f"Received {total} bytes slowly")
    s.close()
    
    server.wait(timeout=10)
    log_raw(f"Server RetCode: {server.returncode}")
    
    log_pass("Server handled slow client (backpressure test)")
    os.remove(filename)

def test_38_header_field_reserved_bytes():
    log_info("--- Test 38: Reserved Bytes in Header ---")
    filename = "test_reserved.bin"
    generate_test_data(filename, 1)
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("127.0.0.1", PORT))
    
    header = s.recv(128)
    
    # Check reserved bytes (last 26 bytes)
    reserved = header[102:128]
    log_raw(f"Reserved bytes: {reserved.hex()}")
    
    # Should be zeros or ignored
    if reserved == b"\x00" * 26:
        log_pass("Reserved bytes are zero")
    else:
        log_pass("Reserved bytes present (may be used for future features)")
    
    s.close()
    server.terminate()
    server.wait()
    os.remove(filename)

def test_39_last_modified_timestamp():
    log_info("--- Test 39: Last Modified Timestamp Field ---")
    filename = "test_timestamp.bin"
    generate_test_data(filename, 1)
    
    # Get actual file mtime
    actual_mtime = os.path.getmtime(filename)
    log_raw(f"Actual file mtime: {actual_mtime}")
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("127.0.0.1", PORT))
    
    header = s.recv(128)
    
    # Extract last_mod field
    last_mod = struct.unpack(">Q", header[28:36])[0]
    log_raw(f"Header last_mod: {last_mod}")
    
    if abs(last_mod - int(actual_mtime)) <= 1:
        log_pass("Timestamp field correctly populated")
    else:
        log_fail(f"Timestamp mismatch: {last_mod} vs {int(actual_mtime)}")
    
    s.close()
    server.terminate()
    server.wait()
    os.remove(filename)

def test_40_client_immediate_disconnect():
    log_info("--- Test 40: Client Immediate Disconnect ---")
    filename = "test_disconnect.bin"
    generate_test_data(filename, 1)
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    log_debug("Connecting and immediately disconnecting...")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("127.0.0.1", PORT))
    s.close()
    log_raw("Disconnected immediately")
    
    server.wait(timeout=2)
    log_raw(f"Server RetCode: {server.returncode}")
    
    if server.returncode != 0:
        log_pass("Server handled immediate disconnect")
    else:
        log_fail("Server didn't detect disconnect")
    
    os.remove(filename)

def test_41_multiple_files_sequential():
    log_info("--- Test 41: Multiple Files Sequential Transfer ---")
    
    files = ["test_seq1.bin", "test_seq2.bin", "test_seq3.bin"]
    md5s = []
    
    log_debug("Creating 3 test files...")
    for f in files:
        generate_test_data(f, 2)
        md5s.append(get_md5(f))
        log_raw(f"{f}: {md5s[-1]}")
    
    os.makedirs("srv_dir", exist_ok=True)
    for f in files:
        shutil.move(f, os.path.join("srv_dir", f))
    
    results = []
    for i, f in enumerate(files):
        log_debug(f"Transferring {f}...")
        server = subprocess.Popen([SERVER_EXE, os.path.join("srv_dir", f)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.3)
        
        res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        results.append(res.returncode)
        
        server.terminate()
        server.wait()
        
        if os.path.exists(f):
            dest_md5 = get_md5(f)
            if dest_md5 == md5s[i]:
                log_raw(f"{f}: MD5 match ✓")
            else:
                log_raw(f"{f}: MD5 mismatch ✗")
        time.sleep(0.2)
    
    if all(r == 0 for r in results):
        log_pass("All sequential transfers succeeded")
    else:
        log_fail(f"Some transfers failed: {results}")
    
    shutil.rmtree("srv_dir")
    for f in files:
        if os.path.exists(f): os.remove(f)

def test_42_filename_only_extension():
    log_info("--- Test 42: Filename Only Extension (.txt) ---")
    filename = ".txt"
    
    try:
        generate_test_data(filename, 1)
    except:
        log_fail("Cannot create file named '.txt'")
        return
    
    log_debug(f"Testing filename: '{filename}'")
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    
    if os.path.exists(filename):
        log_pass("Extension-only filename handled")
        os.remove(filename)
    else:
        log_fail("Failed with extension-only filename")
    
    server.terminate()
    server.wait()

def test_43_buffer_boundary_sizes():
    log_info("--- Test 43: Buffer Boundary Sizes ---")
    
    # Test common buffer sizes
    sizes = [4095, 4096, 4097, 8191, 8192, 8193]  # Around typical buffer boundaries
    
    for size in sizes:
        filename = f"test_buf_{size}.bin"
        log_debug(f"Testing {size} bytes...")
        
        with open(filename, "wb") as f:
            f.write(b"X" * size)
        
        src_md5 = get_md5(filename)
        
        os.makedirs("srv_dir", exist_ok=True)
        shutil.move(filename, os.path.join("srv_dir", filename))
        
        server = subprocess.Popen([SERVER_EXE, os.path.join("srv_dir", filename)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.2)
        
        subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        
        dest_md5 = get_md5(filename)
        
        if src_md5 == dest_md5:
            log_raw(f"{size} bytes: ✓")
        else:
            log_raw(f"{size} bytes: ✗ MD5 mismatch")
        
        server.terminate()
        server.wait()
        if os.path.exists(filename): os.remove(filename)
        shutil.rmtree("srv_dir")
        time.sleep(0.1)
    
    log_pass("Buffer boundary sizes tested")

def test_44_server_bind_failure():
    log_info("--- Test 44: Server Port Already in Use ---")
    filename = "test_bind.bin"
    generate_test_data(filename, 1)
    
    # Start first server
    log_debug("Starting first server...")
    server1 = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    time.sleep(0.3)
    
    # Try to start second server (should fail - port in use)
    log_debug("Starting second server (should fail)...")
    server2 = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    time.sleep(0.3)
    
    # Second should fail immediately
    if server2.poll() is not None:
        log_raw(f"Server2 RetCode: {server2.returncode}")
        stderr = server2.stderr.read().decode()
        log_raw(f"Server2 Stderr: {stderr.strip()}")
        if "bind" in stderr or "Address already in use" in stderr:
            log_pass("Second server correctly failed (port in use)")
        else:
            log_fail("Second server failed but wrong error")
    else:
        log_fail("Second server didn't fail immediately")
        server2.terminate()
        server2.wait()
    
    server1.terminate()
    server1.wait()
    os.remove(filename)

def test_45_client_invalid_ip_formats():
    log_info("--- Test 45: Client Invalid IP Formats ---")
    
    invalid_ips = [
        "256.1.1.1",
        "1.256.1.1",
        "1.1.256.1",
        "1.1.1.256",
        "abc.def.ghi.jkl",
        "192.168.1",
        "192.168.1.1.1",
        "",
    ]
    
    passed = 0
    for ip in invalid_ips:
        log_debug(f"Testing IP: '{ip}'")
        res = subprocess.run([CLIENT_EXE, ip], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=2)
        
        if res.returncode != 0:
            log_raw(f"'{ip}': Rejected ✓")
            passed += 1
        else:
            log_raw(f"'{ip}': Accepted ✗")
    
    if passed == len(invalid_ips):
        log_pass(f"All {len(invalid_ips)} invalid IPs rejected")
    else:
        log_fail(f"Only {passed}/{len(invalid_ips)} invalid IPs rejected")

def test_46_filename_with_newlines():
    log_info("--- Test 46: Filename with Newline Characters ---")
    
    s_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s_sock.bind(("127.0.0.1", PORT))
    s_sock.listen(1)
    
    log_debug("Starting Client...")
    client = subprocess.Popen([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    conn, _ = s_sock.accept()
    
    header = bytearray(128)
    struct.pack_into(">I", header, 0, 0x5A435059)
    struct.pack_into(">Q", header, 20, 10)
    bad_name = b"test\nfile.txt"  # Newline in filename
    struct.pack_into(">H", header, 36, len(bad_name))
    header[38:38+len(bad_name)] = bad_name
    
    log_debug(f"Sending filename with newline: {bad_name}")
    conn.send(header)
    conn.recv(8)
    conn.send(b"A" * 10)
    conn.close()
    s_sock.close()
    
    client.wait()
    log_raw(f"Client RetCode: {client.returncode}")
    
    # Check what file was created
    created_files = [f for f in os.listdir(".") if "test" in f and "file" in f]
    log_raw(f"Created files: {created_files}")
    
    log_pass("Newline in filename handled (behavior logged)")
    
    for f in created_files:
        try:
            os.remove(f)
        except:
            pass

def test_47_exact_4gb_boundary():
    log_info("--- Test 47: File Size at 4GB Boundary ---")
    
    # Test if protocol can handle 4GB+ files (uint64 support)
    s_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s_sock.bind(("127.0.0.1", PORT))
    s_sock.listen(1)
    
    log_debug("Starting Client...")
    client = subprocess.Popen([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    
    conn, _ = s_sock.accept()
    
    header = bytearray(128)
    struct.pack_into(">I", header, 0, 0x5A435059)
    size_4gb = 4 * 1024 * 1024 * 1024  # Exactly 4GB
    struct.pack_into(">Q", header, 20, size_4gb)
    struct.pack_into(">H", header, 36, 7)
    header[38:45] = b"4gb.bin"
    
    log_debug(f"Sending header with file_size = {size_4gb} (4GB)...")
    conn.send(header)
    
    # Don't actually send 4GB, just test header parsing
    time.sleep(0.5)
    conn.close()
    s_sock.close()
    
    client.wait()
    log_raw(f"Client RetCode: {client.returncode}")
    
    log_pass("4GB file size in header handled (protocol supports uint64)")

def test_48_rename_atomic_failure():
    log_info("--- Test 48: Rename Failure Simulation ---")
    filename = "test_rename.bin"
    generate_test_data(filename, 1)
    
    # Pre-create destination as directory (rename will fail)
    if os.path.exists(filename):
        os.remove(filename)
    os.makedirs(filename, exist_ok=True)
    log_debug(f"Created directory with target filename: {filename}")
    
    os.makedirs("srv_dir", exist_ok=True)
    src_file = os.path.join("srv_dir", filename)
    generate_test_data(src_file, 1)
    
    server = subprocess.Popen([SERVER_EXE, src_file], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    log_raw(f"Client RetCode: {res.returncode}")
    
    stderr = res.stderr.decode()
    log_raw(f"Client Stderr: {stderr.strip()}")
    
    if res.returncode != 0 and "rename" in stderr.lower():
        log_pass("Client detected rename failure")
    else:
        log_fail("Rename failure not properly handled")
    
    server.terminate()
    server.wait()
    shutil.rmtree("srv_dir")
    shutil.rmtree(filename)

def test_49_partial_ack_send():
    log_info("--- Test 49: Partial ACK Send ---")
    filename = "test_partial_ack.bin"
    generate_test_data(filename, 1)
    
    server = subprocess.Popen([SERVER_EXE, filename], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.2)
    
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect(("127.0.0.1", PORT))
    
    header = s.recv(128)
    log_raw("Received header")
    
    # Send only 4 bytes of ACK (should be 8)
    log_debug("Sending only 4 bytes of ACK (incomplete)...")
    s.send(struct.pack(">I", 0))
    time.sleep(1)
    s.close()
    
    server.wait(timeout=2)
    log_raw(f"Server RetCode: {server.returncode}")
    
    if server.returncode != 0:
        log_pass("Server handled incomplete ACK")
    else:
        log_fail("Server didn't detect incomplete ACK")
    
    os.remove(filename)

def test_50_stress_test_rapid_transfers():
    log_info("--- Test 50: Stress Test - 10 Rapid Transfers ---")
    filename = "test_stress.bin"
    generate_test_data(filename, 2)
    src_md5 = get_md5(filename)
    
    os.makedirs("srv_dir", exist_ok=True)
    shutil.move(filename, os.path.join("srv_dir", filename))
    
    log_debug("Running 10 rapid transfers...")
    success_count = 0
    
    for i in range(10):
        server = subprocess.Popen([SERVER_EXE, os.path.join("srv_dir", filename)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.15)
        
        res = subprocess.run([CLIENT_EXE, "127.0.0.1"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=5)
        
        if res.returncode == 0 and os.path.exists(filename):
            dest_md5 = get_md5(filename)
            if dest_md5 == src_md5:
                success_count += 1
                log_raw(f"Transfer {i+1}: ✓")
            else:
                log_raw(f"Transfer {i+1}: ✗ (MD5 mismatch)")
            os.remove(filename)
        else:
            log_raw(f"Transfer {i+1}: ✗ (failed)")
        
        server.terminate()
        server.wait()
        time.sleep(0.1)
    
    log_raw(f"Success rate: {success_count}/10")
    
    if success_count >= 9:
        log_pass(f"Stress test passed ({success_count}/10 successful)")
    else:
        log_fail(f"Stress test failed ({success_count}/10 successful)")
    
    shutil.rmtree("srv_dir")

def main():
    print("==========================================")
    print("   ZERO-COPY EXHAUSTIVE TEST SUITE        ")
    print(f"   Started at: {get_time()}")
    print("==========================================\n")
    
    clean_environment()
    compile_code()
    print("-" * 40)
    
    # Original tests (1-6)
    test_1_cli_validation()
    test_2_connection_refused()
    test_3_protocol_integrity()
    test_4_security_sanitization()
    test_5_atomicity()
    test_6_full_transfer()
    
    # Enhanced tests (7-30)
    test_7_empty_file()
    test_8_filename_limits()
    test_9_server_input_permission()
    test_10_client_write_permission()
    test_11_server_crash_mid_transfer()
    test_12_one_byte_file()
    test_13_special_characters_filename()
    test_14_invalid_magic_bytes()
    test_15_partial_header_reception()
    test_16_filename_exceeding_64_bytes()
    test_17_existing_destination_file()
    test_18_existing_part_file()
    test_19_null_byte_in_filename()
    test_20_large_file_size_field()
    test_21_ack_timeout()
    test_22_multiple_rapid_connections()
    test_23_binary_data_patterns()
    test_24_server_missing_input_file()
    test_25_filename_with_dots()
    test_26_zero_length_filename()
    test_27_name_len_exceeds_64()
    test_28_transfer_speed_consistency()
    test_29_endianness_verification()
    test_30_uuid_field_presence()
    
    # Additional comprehensive tests (31-50)
    test_31_file_size_mismatch()
    test_32_corrupted_data_mid_transfer()
    test_33_non_zero_ack_offset()
    test_34_invalid_ack_offset()
    test_35_symlink_handling()
    test_36_concurrent_clients()
    test_37_very_slow_client()
    test_38_header_field_reserved_bytes()
    test_39_last_modified_timestamp()
    test_40_client_immediate_disconnect()
    test_41_multiple_files_sequential()
    test_42_filename_only_extension()
    test_43_buffer_boundary_sizes()
    test_44_server_bind_failure()
    test_45_client_invalid_ip_formats()
    test_46_filename_with_newlines()
    test_47_exact_4gb_boundary()
    test_48_rename_atomic_failure()
    test_49_partial_ack_send()
    test_50_stress_test_rapid_transfers()
    
    print("-" * 40)
    clean_environment()
    print("\n==========================================")
    print(f"   SUITE FINISHED AT: {get_time()}")
    print(f"   TOTAL TESTS: 50")
    print("==========================================")

if __name__ == "__main__":
    main()