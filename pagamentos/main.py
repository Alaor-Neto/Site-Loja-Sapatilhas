import os

import requests
from flask import Flask, render_template, request
from pymongo import MongoClient

app = Flask(__name__)

uri = os.getenv("MONGO_URI", "mongodb://mongodb:27017/")
UTILIZADORES_URL = os.getenv("UTILIZADORES_URL", "http://utilizadores:5000")
ENCOMENDAS_URL = os.getenv("ENCOMENDAS_URL", "http://encomendas:8000")
CATALOGO_URL = os.getenv("CATALOGO_URL", "http://catalogo-stock:8000")

cliente = MongoClient(uri, serverSelectionTimeoutMS=3000)
colecao = cliente["pagamentos"]["pagamentos"]


def obter_preco(sapatilha_id):
    produtos = requests.get(f"{CATALOGO_URL}/api/products").json()
    for produto in produtos:
        if produto["id"] == sapatilha_id:
            return produto["price"]
    return None


@app.get("/")
def inicio():
    return render_template("index.html")


@app.post("/pagamentos")
def pagar():
    token = request.form["token"].strip()
    encomenda_id = request.form["encomenda_id"].strip()
    cartao = request.form["cartao"].strip()

    # 1. de quem é o token? (pergunta aos utilizadores)
    resposta = requests.get(f"{UTILIZADORES_URL}/token/{token}")
    if resposta.status_code != 200:
        return {"erro": "faça login primeiro"}
    utilizador = resposta.json()["utilizador"]

    # 2. a encomenda existe, é desta pessoa e está por pagar?
    resposta = requests.get(f"{ENCOMENDAS_URL}/encomendas/{encomenda_id}")
    if resposta.status_code != 200:
        return {"erro": "encomenda não encontrada"}
    encomenda = resposta.json()
    if encomenda["utilizador"].lower() != utilizador:
        return {"erro": "essa encomenda não é sua"}
    if encomenda["estado"] != "pendente":
        return {"erro": "essa encomenda não está pendente"}

    # 3. cartão fictício e valor a pagar
    if len(cartao) != 16 or not cartao.isdigit():
        return {"erro": "o cartão tem de ter 16 algarismos"}
    preco = obter_preco(encomenda["sapatilha_id"])
    if preco is None:
        return {"erro": "o produto já não existe"}
    valor = preco * encomenda["quantidade"]

    # 4. simulação: cartões terminados em 0000 são recusados
    if cartao.endswith("0000"):
        estado = "recusado"
    else:
        estado = "aprovado"
        # 5. avisa as encomendas de que foi paga
        resposta = requests.put(f"{ENCOMENDAS_URL}/encomendas/{encomenda_id}/estado",
                                json={"estado": "paga"})
        if resposta.status_code != 200:
            return {"erro": "não foi possível atualizar a encomenda"}

    colecao.insert_one({
        "encomenda_id": encomenda_id,
        "utilizador": utilizador,
        "valor": valor,
        "cartao": cartao[-4:],  # só os últimos 4 algarismos
        "estado": estado,
    })
    return {"estado": estado, "valor": valor}


if __name__ == "__main__":
    app.run(host="0.0.0.0")
