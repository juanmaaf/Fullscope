<h1>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.png" />
    <img src="docs/logo-light.png" alt="Fullscope" width="276" height="72" />
  </picture>
</h1>

The open-source net worth observatory: a full-picture view of your financial life, on your own machine.

You provide the financial facts; Fullscope builds the picture: what you own and owe, your net worth, and how it changes over time. It never moves money, and it never sends your data anywhere ([vision](docs/vision.md)).

Status: early development. The latest release tracks accounts, balances, net worth and export.

## Run it

```sh
git clone https://github.com/juanmaaf/Fullscope.git
cd Fullscope
git checkout "$(git tag --list 'v*' --sort=-version:refname | head -n 1)"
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
