#!/bin/sh
set -e
mkdir -p /home/demo/.ssh
cp /pubkey /home/demo/.ssh/authorized_keys
chown -R demo:demo /home/demo/.ssh
chmod 700 /home/demo/.ssh
chmod 600 /home/demo/.ssh/authorized_keys
exec /usr/sbin/sshd -D -e
