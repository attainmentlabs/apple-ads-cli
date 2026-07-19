# Install

Apple Ads CLI can be installed from the public GitHub repository after it is published.

Requires Python 3.13 or newer.

## pipx

```bash
pipx install git+https://github.com/attainmentlabs/apple-ads-cli.git
apple-ads --json doctor
```

## uv

```bash
uv tool install git+https://github.com/attainmentlabs/apple-ads-cli.git
apple-ads --json doctor
```

## Editable source install

```bash
git clone https://github.com/attainmentlabs/apple-ads-cli.git
cd apple-ads-cli
python3 -m pip install -e .
apple-ads --json doctor
```

## Credentials

Use environment variables or a local profile env file.

```bash
export ASA_CLIENT_ID="..."
export ASA_TEAM_ID="..."
export ASA_KEY_ID="..."
export ASA_PRIVATE_KEY_PATH="/path/to/AuthKey.p8"
export ASA_ORG_ID="..."
```

Never commit env files or Apple Ads private keys.
