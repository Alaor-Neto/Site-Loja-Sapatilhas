import os
import secrets
from flask import Flask, flash, redirect, render_template, request, session
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
# chave que assina o cookie da sessão
app.secret_key = os.getenv("SECRET_KEY", "chave-de-desenvolvimento")

uri = os.getenv("MONGO_URI", "mongodb://mongodb:27017/")
cliente = MongoClient(uri, serverSelectionTimeoutMS=3000)
colecao = cliente["utilizadores"]["utilizadores"]
colecao.create_index("utilizador", unique=True)


def ler_formulario():
    utilizador = request.form.get("utilizador", "").strip().lower()
    password = request.form.get("password", "")
    return utilizador, password


def pagina(modo, erro=None):
    return render_template("login.html", modo=modo, erro=erro,
                           utilizador=session.get("utilizador"))


@app.get("/")
def inicio():
    return pagina("login")


@app.post("/login")
def login():
    utilizador, password = ler_formulario()
    registo = colecao.find_one({"utilizador": utilizador})

    if registo is None or not check_password_hash(registo["password"], password):
        return pagina("login", "Utilizador ou palavra-passe errados."), 401

    session.clear()
    session["utilizador"] = utilizador

    # cria um código aleatório e guarda-o no utilizador
    token = secrets.token_hex(16)
    colecao.update_one({"utilizador": utilizador}, {"$set": {"token": token}})
    # o token vai num cookie: o navegador envia-o também aos pagamentos
    resposta = redirect("/")
    resposta.set_cookie("token", token, httponly=True)
    return resposta


@app.get("/registo")
def formulario_registo():
    return pagina("registo")


@app.post("/registo")
def registar():
    utilizador, password = ler_formulario()

    if not utilizador or len(password) < 8:
        return pagina("registo", "Indique o utilizador e uma palavra-passe com 8 ou mais caracteres."), 400

    try:
        colecao.insert_one({
            "utilizador": utilizador,
            # nunca se guarda a palavra-passe, só o hash
            "password": generate_password_hash(password),
        })
    except DuplicateKeyError:
        return pagina("registo", "Esse utilizador já existe."), 409

    flash("Conta criada. Já pode entrar.")
    return redirect("/")


@app.post("/conta/password")
def mudar_password():
    utilizador = session.get("utilizador")
    if utilizador is None:  # sem login não há conta para editar
        return redirect("/")

    atual = request.form["atual"]
    nova = request.form["nova"]
    registo = colecao.find_one({"utilizador": utilizador})

    if not check_password_hash(registo["password"], atual):
        return pagina("login", "A palavra-passe atual está errada."), 400
    if len(nova) < 8:
        return pagina("login", "A nova palavra-passe precisa de 8 ou mais caracteres."), 400

    colecao.update_one({"utilizador": utilizador},
                       {"$set": {"password": generate_password_hash(nova)}})
    flash("Palavra-passe alterada.")
    return redirect("/")


# os outros microserviços perguntam aqui de quem é o token
@app.get("/token/<token>")
def confirmar_token(token):
    registo = colecao.find_one({"token": token})
    if registo is None:
        return {"erro": "token inválido"}, 401
    return {"utilizador": registo["utilizador"]}


@app.post("/sair")
def sair():
    # apaga o token, para deixar de ser aceite
    colecao.update_one({"utilizador": session.get("utilizador")}, {"$set": {"token": ""}})
    session.clear()
    flash("Sessão terminada com sucesso.")
    resposta = redirect("/")
    resposta.delete_cookie("token")
    return resposta


if __name__ == "__main__":
    app.run(host="0.0.0.0")
