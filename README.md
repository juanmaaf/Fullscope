# Fullscope

The open-source net worth observatory: a full-picture view of your financial life, on your own machine.

You provide the financial facts; Fullscope builds the picture: what you own and owe, your net worth, and how it changes over time. It never moves money, and it never sends your data anywhere ([vision](docs/vision.md)).

Status: early development, nothing usable yet.

## Run it

```sh
git clone https://github.com/juanmaaf/Fullscope.git
cd Fullscope
docker compose up --build -d
```

Open <http://localhost:8080>. Updates, backups and remote access: [docs/self-hosting.md](docs/self-hosting.md).

## Where to look

- [docs/vision.md](docs/vision.md): what Fullscope is and isn't.
- [docs/adr](docs/adr/): every architectural decision.
- [CONTRIBUTING.md](CONTRIBUTING.md): development setup.
- [SECURITY.md](SECURITY.md): reporting a vulnerability.

## Licence

[AGPL-3.0](LICENSE).
