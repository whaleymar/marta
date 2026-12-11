import requests

def read_env():
    secrets = {}
    with open(".env", "r") as f:
        for line in f:
            k,v = line.strip().split(' ')
            secrets[k] = v
    return secrets

SECRETS = read_env()

MARTA_API_KEY = SECRETS["MARTA_API_KEY"]
url = f"https://developerservices.itsmarta.com/mcsmrail/itsmarta/railrealtimearrivals/developerservices/traindata?apiKey={MARTA_API_KEY}"

pl = requests.get(url)
print(pl.json())
