# CI/CD Pipeline and Server Configuration

CI/CD strategy:
```
pull_request:
  lint + tests + build check

push to main:
  lint + tests + build + push images

workflow_dispatch / release:
  deploy production after approval
```

## Server Configuration

### SSH Access
The server has three users:
- `deploy` for the deployment only with no password. It is used by the github actions.
- `bcn-admin` with sudo access for administrative tasks.
- `root` for initial setup (root access is restricted).

Each user has a unique ssh key pair.
One of the ssh public keys for the deploy user is added to the github repository secrets.
The connection is established via ssh in the git actions workflow.

### Firewall and SSH Hardening
The server is configured to only allow ssh access.
Therefore we use the following sshd_config:

```
/etc/ssh/sshd_config.d/99-hardening.conf
```

```
PermitRootLogin no
PasswordAuthentication no
PubkeyAuthentication yes
```

```
sshd -t
systemctl reload ssh
```

Update Firewall Settings
```
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw enable
ufw status verbose
```

```
sudo ufw status numbered
```

### Docker
The build and push of the images is done via github actions. 
The images are pushed to the github container registry GHCR. 
The server has docker installed and configured.
A personal access token PAT (classic) is required to authenticate with the GHCR.
```
echo "YOUR_GHCR_READ_TOKEN" | sudo docker login ghcr.io -u YOUR_GITHUB_USERNAME --password-stdin
```

### App setup
Because Docker only runs with root permissions, we need to be careful with the permissions of the app directory.
For convenience, we use the octal notation for the permissions, they can also be used by multiple commands.
They usually consist of three numbers for user (owner), group and other.
The numbers are mapped to the following permissions:
```
0 == --- == no access
1 == --x == execute
2 == -w- == write
3 == -wx == write / execute
4 == r-- == read
5 == r-x == read / execute
6 == rw- == read / write
7 == rwx == read / write / execute
```

e.g `755`
```
user : group : other
read / write / execute : read / execute : read / execute
```
See https://www.cyberciti.biz/faq/linux-unix-permissions-for-user-group-and-other/

Upload directory:
```
sudo mkdir -p /home/deploy/musicspace-upload
sudo chown deploy:deploy /home/deploy/musicspace-upload
sudo chmod 755 /home/deploy/musicspace-upload
```

App directory:
```
sudo mkdir -p /opt/musicspace
sudo chown root:root /opt/musicspace
sudo chmod 755 /opt/musicspace
```

.env file:
```
sudo nano /opt/musicspace/.env
sudo chown root:root /opt/musicspace/.env
sudo chmod 600 /opt/musicspace/.env
```

Deployment script:
```
sudo nano /usr/local/bin/deploy-musicspace
sudo chown root:root /usr/local/bin/deploy-musicspace
sudo chmod 755 /usr/local/bin/deploy-musicspace
```

Sudo access for deploy user:
```
sudo visudo -f /etc/sudoers.d/deploy-musicspace
deploy ALL=(root) NOPASSWD: /usr/local/bin/deploy-musicspace
```

check sudo access for deploy user:
```
sudo -l -U deploy
```

## Deployment

The `sys-src/deploy/deploy-musicspace` script is a copy from the hetzner server that is called by the github action: `.github/workflows/deploy-prduction-vps.yml`.
It needs to be updated manually via ssh on the server and is located at `/usr/local/bin/deploy-musicspace`



