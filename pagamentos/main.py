import os

import requests
from flask import Flask, flash, redirect, render_template, request
from pymongo import MongoClient

app = Flask(__name__)
# necessário para as mensagens (flash)
app.secret_key = os.getenv("SECRET_KEY", "chave-de-desenvolvimento")
app.config["SESSION_COOKIE_NAME"] = "pagamentos_sessao"

uri = os.getenv("MONGO_URI", "mongodb://mongodb:27017/")
UTILIZADORES_URL = os.getenv("UTILIZADORES_URL", "http://utilizadores:5000")
ENCOMENDAS_URL = os.getenv("ENCOMENDAS_URL", "http://encomendas:8000")
CATALOGO_URL = os.getenv("CATALOGO_URL", "http://catalogo-stock:8000")

cliente = MongoClient(uri, serverSelectionTimeoutMS=3000)
colecao = cliente["pagamentos"]["pagamentos"]


def quem_esta_logado():
    # o cookie "token" foi criado no login; os utilizadores dizem de quem é
    token = request.cookies.get("token", "")
    if not token:
        return None
    resposta = requests.get(f"{UTILIZADORES_URL}/token/{token}", timeout=5)
    if resposta.status_code != 200:
        return None
    return resposta.json()  # {"utilizador": ..., "nome": ...}


def obter_produto(sapatilha_id):
    produtos = requests.get(f"{CATALOGO_URL}/api/products", timeout=5).json()
    for produto in produtos:
        if produto["id"] == sapatilha_id:
            return produto
    return None


def encomendas_por_pagar(utilizador):
    lista = []
    for encomenda in requests.get(f"{ENCOMENDAS_URL}/encomendas", timeout=5).json():
        if encomenda["utilizador"].lower() == utilizador and encomenda["estado"] == "pendente":
            produto = obter_produto(encomenda["sapatilha_id"])
            if produto:
                lista.append({"id": encomenda["_id"],
                              "nome": produto["name"],
                              "tamanho": encomenda["tamanho"],
                              "quantidade": encomenda["quantidade"],
                              "valor": produto["price"] * encomenda["quantidade"]})
    return lista


def ha_stock(encomenda):
    # pergunta ao catálogo quantas unidades ainda existem desse tamanho
    resposta = requests.get(f"{CATALOGO_URL}/api/products/{encomenda['sapatilha_id']}"
                            f"/availability/{encomenda['tamanho']}", timeout=5)
    return resposta.json()["quantity"] >= encomenda["quantidade"]


def voltar(mensagem, tipo="erro"):
    # redireciona depois do POST: atualizar a página não repete o pagamento
    flash(mensagem, tipo)
    return redirect("/")


@app.get("/")
def inicio():
    conta = quem_esta_logado()
    if conta is None:
        return render_template("index.html")

    utilizador = conta["utilizador"]
    historico = colecao.find({"utilizador": utilizador}).sort("_id", -1)
    return render_template("index.html", utilizador=utilizador, nome=conta["nome"],
                           encomendas=encomendas_por_pagar(utilizador),
                           historico=list(historico))


@app.post("/pagamentos")
def pagar():
    # 1. quem está logado?
    conta = quem_esta_logado()
    if conta is None:
        return redirect("/")
    utilizador = conta["utilizador"]

    encomenda_id = request.form.get("encomenda_id", "")
    cartao = request.form.get("cartao", "").replace(" ", "")

    # 2. a encomenda existe, é desta pessoa e está por pagar?
    resposta = requests.get(f"{ENCOMENDAS_URL}/encomendas/{encomenda_id}", timeout=5)
    if resposta.status_code != 200:
        return voltar("Encomenda não encontrada.")
    encomenda = resposta.json()
    if encomenda["utilizador"].lower() != utilizador:
        return voltar("Essa encomenda não é sua.")
    if encomenda["estado"] != "pendente":
        return voltar("Essa encomenda não está pendente.")

    # 3. cartão fictício, stock e valor a pagar
    if len(cartao) != 16 or not cartao.isdigit():
        return voltar("O cartão tem de ter 16 algarismos.")
    produto = obter_produto(encomenda["sapatilha_id"])
    if produto is None:
        return voltar("O produto já não existe.")
    if not ha_stock(encomenda):
        return voltar("Já não há stock suficiente para esta encomenda.")
    valor = produto["price"] * encomenda["quantidade"]

    # 4. simulação: cartões terminados em 0000 são recusados
    if cartao.endswith("0000"):
        estado = "recusado"
    else:
        estado = "aprovado"
        # 5. avisa as encomendas de que foi paga
        resposta = requests.put(f"{ENCOMENDAS_URL}/encomendas/{encomenda_id}/estado",
                                json={"estado": "paga"}, timeout=5)
        if resposta.status_code != 200:
            return voltar("Não foi possível atualizar a encomenda.")

    colecao.insert_one({
        "encomenda_id": encomenda_id,
        "utilizador": utilizador,
        "produto": produto["name"],
        "tamanho": encomenda["tamanho"],
        "valor": valor,
        "cartao": cartao[-4:],  # só os últimos 4 algarismos
        "estado": estado,
    })
    return voltar(f"Pagamento {estado}: {valor:.2f} €", "erro" if estado == "recusado" else "ok")


# se outro microserviço estiver desligado, mostra um aviso em vez de rebentar
@app.errorhandler(requests.RequestException)
def servico_em_baixo(erro):
    return render_template("index.html", indisponivel=True), 503


if __name__ == "__main__":
    app.run(host="0.0.0.0")
