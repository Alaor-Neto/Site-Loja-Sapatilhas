import os
from datetime import timedelta

from flask import Flask, flash, redirect, render_template, request, session
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
# chave que assina o cookie da sessão
app.secret_key = os.getenv("SECRET_KEY", "chave-de-desenvolvimento")
# duração da sessão quando se escolhe "Manter sessão iniciada"
app.permanent_session_lifetime = timedelta(days=365)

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
    session.permanent = "manter" in request.form
    return redirect("/")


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


@app.post("/sair")
def sair():
    session.clear()
    flash("Sessão terminada com sucesso.")
    return redirect("/")


if __name__ == "__main__":
    app.run(host="0.0.0.0")
