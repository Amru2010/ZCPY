Need to make this README but first have to improve the protocol properly then will do the documentation work properly.

The compile commands to run the server and client are:

### For Server
```bash
cd server
nasm -f elf64 file_input.asm -o file_input.o
gcc -Wall -O2 -I../include ./server.c ./file_to_socket.c file_input.o -o server.exe
./server.exe test_input.txt
```

### For Client
```bash
cd client
nasm -f elf64 file_write.asm -o file_write.o
gcc -Wall -O2 -I../include ./client.c ./socket_to_file.c file_write.o -o client.exe
./client.exe 127.0.0.1
```

> **NOTE:** Before starting the server and client make sure you have the `test_input.txt` file ready in server folder with some data to test the file transfer