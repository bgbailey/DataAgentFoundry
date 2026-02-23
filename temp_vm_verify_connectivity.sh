cat >/tmp/chat.json <<'EOF'
{"message":"Which customers have outstanding invoices over 90 days?"}
EOF
curl -s -X POST http://localhost:8000/chat -H 'Content-Type: application/json' --data-binary @/tmp/chat.json