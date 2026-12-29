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


def quem_esta_logado():
    # o cookie "token" foi criado no login; os utilizadores dizem de quem é
    token = request.cookies.get("token", "")
    resposta = requests.get(f"{UTILIZADORES_URL}/token/{token}")
    if resposta.status_code != 200:
        return None
    return resposta.json()["utilizador"]


def obter_produto(sapatilha_id):
    produtos = requests.get(f"{CATALOGO_URL}/api/products").json()
    for produto in produtos:
        if produto["id"] == sapatilha_id:
            return produto
    return None


def encomendas_por_pagar(utilizador):
    lista = []
    for encomenda in requests.get(f"{ENCOMENDAS_URL}/encomendas").json():
        if encomenda["utilizador"].lower() == utilizador and encomenda["estado"] == "pendente":
            produto = obter_produto(encomenda["sapatilha_id"])
            if produto:
                lista.append({"id": encomenda["_id"],
                              "nome": produto["name"],
                              "tamanho": encomenda["tamanho"],
                              "valor": produto["price"] * encomenda["quantidade"]})
    return lista


def pagina(utilizador, mensagem=""):
    encomendas = []
    if utilizador:
        encomendas = encomendas_por_pagar(utilizador)
    return render_template("index.html", utilizador=utilizador,
                           encomendas=encomendas, mensagem=mensagem)


@app.get("/")
def inicio():
    return pagina(quem_esta_logado())


@app.post("/pagamentos")
def pagar():
    # 1. quem está logado?
    utilizador = quem_esta_logado()
    if utilizador is None:
        return pagina(None)

    encomenda_id = request.form["encomenda_id"]
    cartao = request.form["cartao"].strip()

    # 2. a encomenda existe, é desta pessoa e está por pagar?
    resposta = requests.get(f"{ENCOMENDAS_URL}/encomendas/{encomenda_id}")
    if resposta.status_code != 200:
        return pagina(utilizador, "Encomenda não encontrada.")
    encomenda = resposta.json()
    if encomenda["utilizador"].lower() != utilizador:
        return pagina(utilizador, "Essa encomenda não é sua.")
    if encomenda["estado"] != "pendente":
        return pagina(utilizador, "Essa encomenda não está pendente.")

    # 3. cartão fictício e valor a pagar
    if len(cartao) != 16 or not cartao.isdigit():
        return pagina(utilizador, "O cartão tem de ter 16 algarismos.")
    produto = obter_produto(encomenda["sapatilha_id"])
    if produto is None:
        return pagina(utilizador, "O produto já não existe.")
    valor = produto["price"] * encomenda["quantidade"]

    # 4. simulação: cartões terminados em 0000 são recusados
    if cartao.endswith("0000"):
        estado = "recusado"
    else:
        estado = "aprovado"
        # 5. avisa as encomendas de que foi paga
        resposta = requests.put(f"{ENCOMENDAS_URL}/encomendas/{encomenda_id}/estado",
                                json={"estado": "paga"})
        if resposta.status_code != 200:
            return pagina(utilizador, "Não foi possível atualizar a encomenda.")

    colecao.insert_one({
        "encomenda_id": encomenda_id,
        "utilizador": utilizador,
        "valor": valor,
        "cartao": cartao[-4:],  # só os últimos 4 algarismos
        "estado": estado,
    })
    return pagina(utilizador, f"Pagamento {estado}: {valor:.2f} €")


if __name__ == "__main__":
    app.run(host="0.0.0.0")
