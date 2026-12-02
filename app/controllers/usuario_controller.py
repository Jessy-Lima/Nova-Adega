
# controllers/usuario_controller.py — Gerenciamento de usuários
# Rotas acessíveis apenas por administradores.

from fastapi import APIRouter, Depends, Request, Form, status
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.usuarios import Usuario
from app.auth import get_admin, hash_senha

router = APIRouter(prefix="/usuarios", tags=["Usuários"])

templates = Jinja2Templates(directory="app/templates")


# ============================================================
# LISTAGEM
# PESQUISA, ORDENAÇÃO E PAGINAÇÃO
# ============================================================

@router.get("/")
def listar_usuarios(
    request: Request,
    busca: str = "",
    pagina: int = 1,
    por_pagina: int = 14,
    ordenar: str = "nome_asc",
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """Lista os usuários com pesquisa, ordenação e paginação."""

    # Garante que a página seja válida
    if pagina < 1:
        pagina = 1

    # Limita a quantidade de registros por página
    por_pagina = max(1, min(por_pagina, 100))

    # OPÇÕES DE ORDENAÇÃO
    ordenacoes = {
        "nome_asc": Usuario.nome.asc(),
        "nome_desc": Usuario.nome.desc(),

        "email_asc": Usuario.email.asc(),
        "email_desc": Usuario.email.desc(),

        "perfil": Usuario.role.asc(),

        "ativos": Usuario.ativo.desc(),
        "inativos": Usuario.ativo.asc(),

        "recentes": Usuario.criando_em.desc()
    }

    # Evita opções de ordenação inválidas
    if ordenar not in ordenacoes:
        ordenar = "nome_asc"

    # CONSULTA DOS USUÁRIOS
    query = db.query(Usuario)

    # PESQUISA POR NOME OU E-MAIL
    if busca.strip():

        termo = f"%{busca.strip()}%"

        query = query.filter(
            Usuario.nome.ilike(termo) |
            Usuario.email.ilike(termo)
        )

    # TOTAL DE USUÁRIOS ENCONTRADOS
    total_usuarios = query.count()

    # CALCULA O TOTAL DE PÁGINAS
    total_paginas = max(
        1,
        (total_usuarios + por_pagina - 1) // por_pagina
    )

    # Evita acessar uma página inexistente
    if pagina > total_paginas:
        pagina = total_paginas

    # BUSCA OS USUÁRIOS DA PÁGINA ATUAL
    usuarios = (
        query
        .order_by(
            ordenacoes[ordenar],
            Usuario.nome.asc()
        )
        .offset((pagina - 1) * por_pagina)
        .limit(por_pagina)
        .all()
    )

    # ENVIA OS DADOS PARA O HTML
    return templates.TemplateResponse(
        request,
        "usuarios/index.html",
        {
            "request": request,
            "usuario": admin,
            "usuarios": usuarios,

            "busca": busca,
            "ordenar": ordenar,

            "pagina": pagina,
            "por_pagina": por_pagina,

            "total_usuarios": total_usuarios,
            "total_paginas": total_paginas
        }
    )


# ============================================================
# CADASTRO
# ============================================================

@router.get("/novo")
def form_novo_usuario(
    request: Request,
    admin=Depends(get_admin)
):
    """Exibe o formulário de cadastro de novo usuário."""

    return templates.TemplateResponse(
        request,
        "usuarios/form.html",
        {
            "request": request,
            "usuario": admin,
            "editando": None
        }
    )


@router.post("/novo")
def criar_usuario(
    request: Request,
    nome: str = Form(...),
    email: str = Form(...),
    senha: str = Form(...),
    role: str = Form(...),
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """Processa o formulário e cria o usuário no banco."""

    # Verifica duplicidade de e-mail
    existente = db.query(Usuario).filter(
        Usuario.email == email
    ).first()

    if existente:
        return templates.TemplateResponse(
            request,
            "usuarios/form.html",
            {
                "request": request,
                "usuario": admin,
                "editando": None,
                "erro": "Este e-mail já está cadastrado.",
                "valores": {
                    "nome": nome,
                    "email": email,
                    "role": role
                }
            },
            status_code=400
        )

    # Valida o perfil
    if role not in ("admin", "operador"):
        return templates.TemplateResponse(
            request,
            "usuarios/form.html",
            {
                "request": request,
                "usuario": admin,
                "editando": None,
                "erro": "Perfil de acesso inválido.",
                "valores": {
                    "nome": nome,
                    "email": email,
                    "role": role
                }
            },
            status_code=400
        )

    # Cria o novo usuário
    novo = Usuario(
        nome=nome,
        email=email,
        senha_hash=hash_senha(senha),
        role=role,
    )

    db.add(novo)
    db.commit()

    return RedirectResponse(
        url="/usuarios?criado=ok",
        status_code=302
    )


# ============================================================
# EDIÇÃO
# ============================================================

@router.get("/{usuario_id}/editar")
def form_editar_usuario(
    usuario_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """Exibe o formulário preenchido com os dados atuais."""

    editando = db.query(Usuario).filter(
        Usuario.id == usuario_id
    ).first()

    if not editando:
        return RedirectResponse(
            url="/usuarios",
            status_code=302
        )

    return templates.TemplateResponse(
        request,
        "usuarios/form.html",
        {
            "request": request,
            "usuario": admin,
            "editando": editando
        }
    )


@router.post("/{usuario_id}/editar")
def editar_usuario(
    usuario_id: int,
    request: Request,
    nome: str = Form(...),
    email: str = Form(...),
    role: str = Form(...),
    senha: str = Form(""),
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """Atualiza os dados do usuário."""

    editando = db.query(Usuario).filter(
        Usuario.id == usuario_id
    ).first()

    if not editando:
        return RedirectResponse(
            url="/usuarios",
            status_code=302
        )

    # Verifica se o e-mail já pertence a outro usuário
    conflito = db.query(Usuario).filter(
        Usuario.email == email,
        Usuario.id != usuario_id
    ).first()

    if conflito:
        return templates.TemplateResponse(
            request,
            "usuarios/form.html",
            {
                "request": request,
                "usuario": admin,
                "editando": editando,
                "erro": "Este e-mail já está em uso por outro usuário.",
            },
            status_code=400
        )

    # Valida o perfil
    if role not in ("admin", "operador"):
        return templates.TemplateResponse(
            request,
            "usuarios/form.html",
            {
                "request": request,
                "usuario": admin,
                "editando": editando,
                "erro": "Perfil de acesso inválido.",
            },
            status_code=400
        )

    # Atualiza os campos
    editando.nome = nome
    editando.email = email
    editando.role = role

    # Altera a senha somente se uma nova foi informada
    if senha.strip():
        editando.senha_hash = hash_senha(senha)

    db.commit()

    return RedirectResponse(
        url="/usuarios?editado=ok",
        status_code=302
    )


# ============================================================
# ATIVAR / DESATIVAR
# ============================================================

@router.post("/{usuario_id}/toggle-ativo")
def toggle_ativo(
    usuario_id: int,
    db: Session = Depends(get_db),
    admin=Depends(get_admin)
):
    """
    Alterna o status ativo/inativo do usuário.

    Mantém o histórico dos usuários cadastrados.
    Um administrador não pode desativar a própria conta.
    """

    usuario = db.query(Usuario).filter(
        Usuario.id == usuario_id
    ).first()

    if not usuario:
        return RedirectResponse(
            url="/usuarios",
            status_code=302
        )

    # Proteção: administrador não pode desativar a si mesmo
    if usuario.email == admin.get("sub"):
        return RedirectResponse(
            url="/usuarios?erro=autoproprio",
            status_code=302
        )

    usuario.ativo = not usuario.ativo

    db.commit()

    return RedirectResponse(
        url="/usuarios",
        status_code=302
    )
