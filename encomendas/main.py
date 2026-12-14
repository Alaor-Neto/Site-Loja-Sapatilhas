import os

import requests
from bson import ObjectId
from bson.errors import InvalidId
from flask import Flask, jsonify, request
from pymongo import MongoClient

app = Flask(__name__)

uri = os.getenv("MONGO_URI", "mongodb://mongo:27017/")
CATALOGO_URL = os.getenv("CATALOGO_URL", "http://catalogo:8000")

cliente = MongoClient(uri, serverSelectionTimeoutMS=3000)
colecao = cliente["encomendas"]["encomendas"]


def converter(encomenda):
    encomenda["_id"] = str(encomenda["_id"])
    return encomenda


@app.errorhandler(InvalidId)
def id_invalido(erro):
    return jsonify(erro="id inválido"), 400


@app.errorhandler(requests.RequestException)
def catalogo_indisponivel(erro):
    return jsonify(erro="catálogo indisponível"), 503


@app.get("/encomendas")
def listar_encomendas():
    return jsonify([converter(e) for e in colecao.find()])


@app.get("/encomendas/<id>")
def ver_encomenda(id):
    encomenda = colecao.find_one({"_id": ObjectId(id)})
    if encomenda is None:
        return jsonify(erro="encomenda não encontrada"), 404
    return jsonify(converter(encomenda))


@app.post("/encomendas")
def criar_encomenda():
    dados = request.get_json()
    sapatilha_id = dados["sapatilha_id"]
    tamanho = dados["tamanho"]
    quantidade = dados.get("quantidade", 1)

    # Pergunta ao catálogo se há stock desse tamanho
    resposta = requests.get(
        f"{CATALOGO_URL}/sapatilhas/{sapatilha_id}/disponibilidade",
        params={"tamanho": tamanho, "quantidade": quantidade},
        timeout=3,
    )
    if resposta.status_code != 200:
        return jsonify(erro="sapatilha não encontrada"), 404
    if not resposta.json()["disponivel"]:
        return jsonify(erro="sem stock para esse tamanho"), 409

    encomenda = {
        "utilizador": dados["utilizador"],
        "sapatilha_id": sapatilha_id,
        "tamanho": tamanho,
        "quantidade": quantidade,
        "estado": "pendente",
    }
    resultado = colecao.insert_one(encomenda)
    return jsonify(id=str(resultado.inserted_id), estado="pendente"), 201


@app.put("/encomendas/<id>/estado")
def atualizar_estado(id):
    novo_estado = request.get_json()["estado"]
    if novo_estado not in ("paga", "cancelada"):
        return jsonify(erro="estado inválido (use 'paga' ou 'cancelada')"), 400

    encomenda = colecao.find_one({"_id": ObjectId(id)})
    if encomenda is None:
        return jsonify(erro="encomenda não encontrada"), 404
    if encomenda["estado"] != "pendente":
        return jsonify(erro="só encomendas pendentes podem mudar de estado"), 409

    if novo_estado == "paga":
        # Pagamento confirmado: retira o stock no catálogo
        resposta = requests.put(
            f"{CATALOGO_URL}/sapatilhas/{encomenda['sapatilha_id']}/stock",
            json={
                "tamanho": encomenda["tamanho"],
                "alteracao": -encomenda["quantidade"],
            },
            timeout=3,
        )
        if resposta.status_code != 200:
            return jsonify(erro="não foi possível retirar o stock"), 409

    colecao.update_one({"_id": ObjectId(id)}, {"$set": {"estado": novo_estado}})
    return jsonify(estado=novo_estado)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000)