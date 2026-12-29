# PostgreSQL backups for the Olympiad VPS

The systemd timer backs up only the `olympiad` database in the `olympiad-pg-live` Docker project. It checks the volume name. Before cutover this contains only the prepared schema and generated Django metadata. Keep the existing SQLite job running while SQLite serves the site. Leave the rehearsal database separate.

## Daily run

The VPS creates a custom-format PostgreSQL dump at 04:15 Tehran time. It checks that pg_restore can read the archive, encrypts it with the Mac's public certificate and publishes an encrypted file plus its SHA-256 checksum under `/var/backups/olympiad-postgres`. Plaintext is temporary in `/run`. Check free memory and space there as the site grows. Systemd retries a failed run and catches up after downtime. Only successful backup pairs older than 30 days are eligible for pruning. The VPS keeps at least seven successful copies.

The server holds only the public certificate in `/etc/olympiad-backup/recipient.pem`. Keep an encrypted, independently recoverable copy of the Mac's `~/.ssh/olympiad-vps/pg-backup/` folder in an approved offline vault. Losing the private recovery key loses access to every archive encrypted for it. Preserve earlier keys across rotations. Never commit or send recovery keys to the VPS.

To reinstall on Ubuntu with the same Docker layout, provision the public certificate, create a root-owned output directory with group ubuntu and mode 0750, and install these files from a reviewed checkout.

```bash
sudo install -d -o root -g ubuntu -m 0750 /var/backups/olympiad-postgres
sudo install -o root -g root -m 0755 deploy/backup-postgres.sh /usr/local/sbin/olympiad-pg-backup
sudo install -o root -g root -m 0644 deploy/systemd/olympiad-pg-backup.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start olympiad-pg-backup.service
sudo systemctl enable --now olympiad-pg-backup.timer
```

Check the timer and last result with the following commands. The service normally exits between runs.

```bash
systemctl list-timers olympiad-pg-backup.timer
systemctl show olympiad-pg-backup.service -p Result -p ExecMainStatus
sudo journalctl -u olympiad-pg-backup.service -n 25 --no-pager
```

## Encrypted Mac copies and recovery test

With the `olympiad-vps` SSH alias already configured, run `bash deploy/install-mac-backups.sh` once as the logged-in user. The LaunchAgent runs at login and every hour while the Mac is available. If offline it can catch up while archives still exist on the server. It verifies checksums, refuses conflicting copies and never prunes the Mac. Review disk usage and the sync log regularly. To pull immediately and test one archive in a disposable local PostgreSQL 17 container, use the commands below from the repository root. Start Docker Desktop and have the postgres:17 image locally. The verifier uses Homebrew OpenSSL 3 at `/opt/homebrew/bin/openssl` or the executable specified by `OPENSSL_BIN`.

```bash
folder="$HOME/Library/Application Support/olympiad-backups"
/usr/bin/python3 -I "$folder/pull-postgres-backups.py"
tail -n 8 "$folder/sync.log"
ls -lt "$folder/archives"
bash deploy/verify-mac-restore.sh olympiad-YYYYMMDDTHHMMSSZ.dump.cms
```

Use the actual filename. The verifier decrypts into memory, restores into temporary storage with networking disabled and reports a digest covering all rows and sequence states. It removes the test container on exit. Compare with the digest of `deploy/postgres-fingerprint.sql` at the same frozen point in time. After the final import and before opening writes, run the service, sync and verify another restore. Check user logins and downloads separately.

The archive covers one database. Retain the release, role initialization SQL, private deployment configuration and a separate copy of the Parspack file contents. Never restore an untrusted archive into production.

## Education API grants during recovery

Keep object ownership and access control lists (ACLs) in the dump and restore. PostgreSQL stores role definitions at the cluster level, so a fresh cluster needs the roles named in the archive before restoration. The Mac verifier creates `olympiad_app` and `olympiad_education_reader` as `NOLOGIN` roles in its disposable container. This lets it restore both older archives and archives with reader grants without using live credentials.

For a real recovery, provision the application and reader roles separately and verify their database access before restarting the services. The same-cluster check in `deploy/check-postgres-restore.sh` uses existing roles and revokes `PUBLIC` connection access only on the newly created scratch database before restoring any data. Its owner `olympiad_app` retains access for the migration check. Backup scheduling, encryption and retention stay unchanged.
