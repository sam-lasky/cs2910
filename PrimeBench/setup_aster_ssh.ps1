$key = "$HOME\.ssh\id_ed25519"

if (!(Test-Path $key)) {
    ssh-keygen -t ed25519 -f $key
}

1..20 | Where-Object { $_ -ne 3 } | ForEach-Object {
    Get-Content "$key.pub" | ssh "USERNAME@aster$_" "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
}
