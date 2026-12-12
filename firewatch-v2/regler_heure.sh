#!/bin/bash
# Met le Pi à l'heure au démarrage grâce à l'en-tête "Date" d'un site web (marche même si le réseau bloque NTP).
# Installation (une fois) :  sudo bash regler_heure.sh installer
if [ "$1" = "installer" ]; then
    cp "$(readlink -f "$0")" /usr/local/bin/regler_heure.sh && chmod +x /usr/local/bin/regler_heure.sh
    cat > /etc/systemd/system/regler-heure.service <<'EOF'
[Unit]
Description=Mise a l'heure du Pi par Internet (FireWatch)
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/bin/regler_heure.sh

[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload && systemctl enable regler-heure.service
fi
for essai in $(seq 1 30); do
    for site in https://www.google.com https://api.telegram.org https://www.cloudflare.com; do
        d=$(curl -sI -m 5 "$site" | grep -i '^date:' | cut -d' ' -f2- | tr -d '\r')
        if [ -n "$d" ]; then
            date -s "$d" >/dev/null && echo "Heure réglée : $(date)  (source $site)"
            exit 0
        fi
    done
    sleep 5
done
echo "Impossible de régler l'heure (pas d'Internet)"
exit 1
