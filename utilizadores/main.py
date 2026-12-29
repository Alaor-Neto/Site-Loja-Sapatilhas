import os
import secrets
from flask import Flask, flash, redirect, render_template, request
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
# chave que assina o cookie das mensagens (flash)
app.secret_key = os.getenv("SECRET_KEY", "chave-de-desenvolvimento")
# nome próprio, para não chocar com o cookie dos pagamentos (os dois estão em localhost)
app.config["SESSION_COOKIE_NAME"] = "utilizadores_sessao"

uri = os.getenv("MONGO_URI", "mongodb://mongodb:27017/")
cliente = MongoClient(uri, serverSelectionTimeoutMS=3000)
colecao = cliente["utilizadores"]["utilizadores"]
colecao.create_index("utilizador", unique=True)


def utilizador_atual():
    # está logado quem tiver no cookie um token que existe na base de dados
    token = request.cookies.get("token", "")
    if not token:
        return None
    return colecao.find_one({"token": token})


def nome_de(registo):
    # contas criadas antes de existir o campo "nome" mostram o utilizador
    return registo.get("nome") or registo["utilizador"]


def pagina(ficheiro, registo=None, **dados):
    if registo:
        dados["utilizador"] = registo["utilizador"]
        dados["nome"] = nome_de(registo)
    return render_template(ficheiro, **dados)


@app.get("/")
def inicio():
    registo = utilizador_atual()
    if registo is None:
        return pagina("login.html", modo="login")
    return pagina("inicio.html", registo, ativo="inicio")


@app.post("/login")
def login():
    utilizador = request.form.get("utilizador", "").strip().lower()
    password = request.form.get("password", "")
    registo = colecao.find_one({"utilizador": utilizador})

    if registo is None or not check_password_hash(registo["password"], password):
        return pagina("login.html", modo="login",
                      erro="Utilizador ou palavra-passe errados."), 401

    # cria um código aleatório e guarda-o no utilizador
    token = secrets.token_hex(16)
    colecao.update_one({"utilizador": utilizador}, {"$set": {"token": token}})

    flash(f"Sessão iniciada. Olá, {nome_de(registo)}!")
    # o token vai num cookie: o navegador envia-o também aos pagamentos
    resposta = redirect("/")
    resposta.set_cookie("token", token, httponly=True)
    return resposta


@app.get("/registo")
def formulario_registo():
    return pagina("login.html", modo="registo")


@app.post("/registo")
def registar():
    nome = request.form.get("nome", "").strip()
    utilizador = request.form.get("utilizador", "").strip().lower()
    password = request.form.get("password", "")

    if not nome or not utilizador or len(password) < 8:
        return pagina("login.html", modo="registo",
                      erro="Preencha o nome, o utilizador e uma palavra-passe com 8 ou mais caracteres."), 400

    try:
        colecao.insert_one({
            "utilizador": utilizador,
            "nome": nome,
            # nunca se guarda a palavra-passe, só o hash
            "password": generate_password_hash(password),
        })
    except DuplicateKeyError:
        return pagina("login.html", modo="registo", erro="Esse utilizador já existe."), 409

    flash("Conta criada. Já pode entrar.")
    return redirect("/")


@app.get("/conta")
def conta():
    registo = utilizador_atual()
    if registo is None:  # sem login não há conta para ver
        return redirect("/")
    return pagina("conta.html", registo, ativo="conta")


@app.post("/conta/nome")
def mudar_nome():
    registo = utilizador_atual()
    if registo is None:
        return redirect("/")

    # muda só o nome; o utilizador (login) fica igual, porque as encomendas usam-no
    nome = request.form.get("nome", "").strip()
    if not nome:
        flash("O nome não pode ficar vazio.", "erro")
    else:
        colecao.update_one({"_id": registo["_id"]}, {"$set": {"nome": nome}})
        flash("Nome alterado.")
    return redirect("/conta")


@app.post("/conta/password")
def mudar_password():
    registo = utilizador_atual()
    if registo is None:
        return redirect("/")

    atual = request.form.get("atual", "")
    nova = request.form.get("nova", "")

    if not check_password_hash(registo["password"], atual):
        flash("A palavra-passe atual está errada.", "erro")
    elif len(nova) < 8:
        flash("A nova palavra-passe precisa de 8 ou mais caracteres.", "erro")
    else:
        colecao.update_one({"_id": registo["_id"]},
                           {"$set": {"password": generate_password_hash(nova)}})
        flash("Palavra-passe alterada.")
    return redirect("/conta")


# os outros microserviços perguntam aqui de quem é o token
@app.get("/token/<token>")
def confirmar_token(token):
    registo = colecao.find_one({"token": token})
    if registo is None:
        return {"erro": "token inválido"}, 401
    return {"utilizador": registo["utilizador"], "nome": nome_de(registo)}


@app.post("/sair")
def sair():
    registo = utilizador_atual()
    if registo:
        # apaga o token, para deixar de ser aceite
        colecao.update_one({"_id": registo["_id"]}, {"$set": {"token": ""}})
    flash("Sessão terminada com sucesso.")
    resposta = redirect("/")
    resposta.delete_cookie("token")
    return resposta


if __name__ == "__main__":
    app.run(host="0.0.0.0")
