FROM alpine:3.20
RUN apk add --no-cache openssh-server shadow \
 && adduser -D -s /bin/sh demo \
 && echo 'demo:demo' | chpasswd \
 && ssh-keygen -A
COPY sshd_config /etc/ssh/sshd_config
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
EXPOSE 2222
ENTRYPOINT ["/entrypoint.sh"]
