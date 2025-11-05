from __future__ import annotations
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from fastapi import FastAPI
from ariadne.asgi import GraphQL
from contextlib import asynccontextmanager

from playhouse.shortcuts import model_to_dict

from ariadne import (
    QueryType,
    MutationType,
    ObjectType,
    make_executable_schema,
    ScalarType,
)

from peewee import (
    SqliteDatabase,
    Model,
    AutoField,
    CharField,
    DateTimeField,
    ForeignKeyField,
    CompositeKey,
    IntegrityError,
)

##--------------------------------------
## Banco de Dados
##--------------------------------------
DB = SqliteDatabase(
    "alunos.db",
    pragmas={
        "journal_mode": "wal",
        "foreign_keys": 1,
        "synchronous": 1,
    },
    check_same_thread=False,
)


##--------------------------------------
## Classes (Models)
##--------------------------------------
class BaseModel(Model):
    class Meta:
        database = DB


class Curso(BaseModel):
    id = AutoField()
    nome = CharField()
    codigo = CharField(unique=True)  # ADM, ENGCOMP
    criado_em = DateTimeField(default=lambda: datetime.now(timezone.utc))


class Disciplina(BaseModel):
    id = AutoField()
    nome = CharField()
    codigo = CharField(unique=True)
    curso = ForeignKeyField(Curso, null=True, backref="disciplinas", on_delete="SET NULL")
    criado_em = DateTimeField(default=lambda: datetime.now(timezone.utc))


class Aluno(BaseModel):
    id = AutoField()
    nome = CharField()
    email = CharField(unique=True)
    curso = ForeignKeyField(Curso, null=True, backref="alunos", on_delete="SET NULL")
    criado_em = DateTimeField(default=lambda: datetime.now(timezone.utc))


class AlunoDisciplina(BaseModel):
    aluno = ForeignKeyField(Aluno, backref="matriculas", on_delete="CASCADE")
    disciplina = ForeignKeyField(Disciplina, backref="matriculas", on_delete="CASCADE")
    criado_em = DateTimeField(default=lambda: datetime.now(timezone.utc))

    class Meta:
        primary_key = CompositeKey("aluno", "disciplina")


##--------------------------------------
## Fast API lifecycle (Inicialização)
##--------------------------------------
app = FastAPI(title="GraphQL com ORM peewee e SQLite")

@asynccontextmanager
async def lifespan(app: FastAPI):
    # -------- Startup --------
    DB.connect(reuse_if_open=True)
    DB.create_tables([Curso, Disciplina, Aluno, AlunoDisciplina])
    print("✅ Banco conectado e tabelas criadas")
    
    yield  # <- ponto onde a aplicação roda normalmente

    # -------- Shutdown --------
    if not DB.is_closed():
        DB.close()
        print("🛑 Banco fechado")

app = FastAPI(
    title="GraphQL com ORM peewee e SQLite",
    lifespan=lifespan
)

# --------------------------------
# SDL (Schema Definition Language)
# --------------------------------

type_defs = """
scalar DateTime

type Curso{
    id: ID!
    nome: String!
    codigo: String!
    criado_em: DateTime!
    disciplinas: [Disciplina!]!
    alunos:[Aluno!]!
}

type Disciplina{
    id: ID!
    nome: String!
    codigo: String!
    criado_em: DateTime!
    curso: Curso
    alunos: [Aluno!]!    
}

type Aluno{
    id: ID!
    nome: String!
    email: String!
    curso: Curso
    disciplinas: [Disciplina!]!
    criado_em: DateTime!
}

input NovoAlunoInput{
    nome: String!
    email: String!
    curso: ID
}

input AtualizaAlunoInput{
    nome: String
    email: String
    curso: ID
}

input NovoCursoInput{
    nome: String!
    codigo: String!
}

input AtualizaCursoInput{
    nome: String
    codigo: String
}

input NovaDisciplinaInput{
    nome: String!
    codigo: String!
    cursoId: ID
}

input AtualizaDisciplinaInput{
    nome: String
    codigo: String
    cursoId: ID
}

type Query{
    alunos: [Aluno!]!
    alunoPorId(id: ID!): Aluno

    cursos: [Curso!]!
    cursoPorId(id: ID!): Curso

    disciplinas: [Disciplina!]!
    disciplinaPorId(id: ID!): Disciplina

    disciplinasPorAluno(alunoId: ID!): [Disciplina!]!
    alunosPorDisciplina(disciplinaId: ID!): [Aluno!]!
}

type Mutation{
    criarAluno(dados: NovoAlunoInput!): Aluno!
    atualizarAluno(id: ID!, dados: AtualizaAlunoInput!): Aluno!
    removerAluno(id: ID!): Boolean!

    criarCurso(dados: NovoCursoInput!): Curso!
    atualizarCurso(id: ID!, dados: AtualizaCursoInput!): Curso!
    removerCurso(id: ID!): Boolean!

    criarDisciplina(dados: NovaDisciplinaInput!): Disciplina!
    atualizarDisciplina(id: ID!, dados: AtualizaDisciplinaInput!): Disciplina!
    removerDisciplina(id: ID!): Boolean!

    matricularAluno(alunoId: ID!, disciplinaId: ID!): Boolean!
    desmatricularAluno(alunoId: ID!, disciplinaId: ID!): Boolean!
}
"""

# --------------------------------
# Scalars
# --------------------------------
DateTime = ScalarType("DateTime")


@DateTime.serializer
def serialize_datetime(value):
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return str(value)


# --------------------------------
# Resolvers
# --------------------------------

query = QueryType()
mutation = MutationType()

# ----------------------------------
# Disciplinas [Query e Mutation]
# ----------------------------------
@query.field("disciplinas")
def resolve_disciplinas(*_):
    return list(Disciplina.select().order_by(Disciplina.id))


@query.field("disciplinaPorId")
def resolve_disciplina_por_id(*_, id: str):
    return Disciplina.get_or_none(Disciplina.id == int(id))


@mutation.field("criarDisciplina")
def resolve_criar_disciplina(*_, dados: Dict[str, Any]):
    nome = (dados.get("nome") or "").strip()
    codigo = (dados.get("codigo") or "").strip().upper()
    curso_id = dados.get("cursoId")

    if not nome or not codigo:
        raise ValueError("'nome' e 'codigo' são obrigatórios")

    curso = None
    if curso_id is not None:
        curso = Curso.get_or_none(Curso.id == int(curso_id))
        if not curso:
            raise ValueError("Curso informado não existe")

    try:
        d = Disciplina.create(nome=nome, codigo=codigo, curso=curso)
    except IntegrityError:
        raise ValueError("Código de disciplina já cadastrado")
    return d


@mutation.field("atualizarDisciplina")
def resolve_atualizar_disciplina(*_, id: str, dados: Dict[str, Any]):
    d = Disciplina.get_or_none(Disciplina.id == int(id))

    if not d:
        raise ValueError("Disciplina não encontrada")

    if dados.get("nome") is not None:
        d.nome = dados["nome"].strip()

    if dados.get("codigo") is not None:
        novo = dados["codigo"].strip().upper()
        if Disciplina.select().where((Disciplina.codigo == novo) & (Disciplina.id != d.id)).exists():
            raise ValueError("Código da disciplina já cadastrado")
        d.codigo = novo

    if "cursoId" in dados:
        cid = dados.get("cursoId")
        if cid is None:
            d.curso = None
        else:
            curso = Curso.get_or_none(Curso.id == int(cid))
            if not curso:
                raise ValueError("Curso informado não existe")
            d.curso = curso

    d.save()
    return d


@mutation.field("removerDisciplina")
def resolve_remover_disciplina(*_, id: str) -> bool:
    d = Disciplina.get_or_none(Disciplina.id == int(id))
    if not d:
        raise ValueError("Disciplina não encontrada!")
    d.delete_instance(recursive=True)
    return True


# ----------------------------------
# Curso [Query e Mutation]
# ----------------------------------
@query.field("cursos")
def resolve_cursos(*_):
    return list(Curso.select().order_by(Curso.id))


@query.field("cursoPorId")
def resolve_curso_por_id(*_, id: str):
    return Curso.get_or_none(Curso.id == int(id))


@mutation.field("criarCurso")
def resolve_criar_curso(*_, dados: Dict[str, Any]):
    nome = (dados.get("nome") or "").strip()
    codigo = (dados.get("codigo") or "").strip().upper()

    if not nome or not codigo:
        raise ValueError("'nome' e 'codigo' são obrigatórios")
    try:
        c = Curso.create(nome=nome, codigo=codigo)
    except IntegrityError:
        raise ValueError("Código de curso já cadastrado")
    return c


@mutation.field("atualizarCurso")
def resolve_atualizar_curso(*_, id: str, dados: Dict[str, Any]):
    c = Curso.get_or_none(Curso.id == int(id))

    if not c:
        raise ValueError("Curso não encontrado")

    if dados.get("nome") is not None:
        c.nome = dados["nome"].strip()

    if dados.get("codigo") is not None:
        novo = dados["codigo"].strip().upper()
        if Curso.select().where((Curso.codigo == novo) & (Curso.id != c.id)).exists():
            raise ValueError("Código de curso já cadastrado")
        c.codigo = novo

    c.save()
    return c


@mutation.field("removerCurso")
def resolve_remover_curso(*_, id: str) -> bool:
    c = Curso.get_or_none(Curso.id == int(id))
    if not c:
        raise ValueError("Curso não encontrado!")
    c.delete_instance(recursive=True)
    return True


# ----------------------------------
# Aluno [Query e Mutation]
# ----------------------------------
@query.field("alunos")
def resolve_alunos(*_):
    return list(Aluno.select().order_by(Aluno.id))


@query.field("alunoPorId")
def resolve_aluno_por_id(*_, id: str):
    return Aluno.get_or_none(Aluno.id == int(id))


@mutation.field("criarAluno")
def resolve_criar_aluno(*_, dados: Dict[str, Any]):
    nome = (dados.get("nome") or "").strip()
    email = (dados.get("email") or "").strip().lower()
    curso_id = dados.get("curso")

    if not nome or not email:
        raise ValueError("'nome' e 'email' são obrigatórios")

    curso = None
    if curso_id is not None:
        curso = Curso.get_or_none(Curso.id == int(curso_id))
        if not curso:
            raise ValueError("Curso informado não existe")

    try:
        a = Aluno.create(nome=nome, email=email, curso=curso)
    except IntegrityError:
        raise ValueError("E-mail já cadastrado")
    return a


@mutation.field("atualizarAluno")
def resolve_atualizar_aluno(*_, id: str, dados: Dict[str, Any]):
    a = Aluno.get_or_none(Aluno.id == int(id))
    if not a:
        raise ValueError(f"Aluno id={id} não encontrado")

    if dados.get("nome") is not None:
        a.nome = dados["nome"].strip()

    if dados.get("email") is not None:
        novo_email = dados["email"].strip().lower()
        if novo_email != a.email and Aluno.select().where(Aluno.email == novo_email).exists():
            raise ValueError("E-mail já cadastrado")
        a.email = novo_email

    if "curso" in dados:
        cid = dados.get("curso")
        if cid is None:
            a.curso = None
        else:
            curso = Curso.get_or_none(Curso.id == int(cid))
            if not curso:
                raise ValueError("Curso informado não existe")
            a.curso = curso

    a.save()
    return a


@mutation.field("removerAluno")
def resolve_remover_aluno(*_, id: str) -> bool:
    a = Aluno.get_or_none(Aluno.id == int(id))
    if not a:
        raise ValueError(f"Aluno id={id} não encontrado")
    a.delete_instance()
    return True


# ----------------------------------
# Disciplinas Por Aluno [Query]
# ----------------------------------
@query.field("disciplinasPorAluno")
def resolve_disciplinas_por_aluno(*_, alunoId: str):
    a = Aluno.get_or_none(Aluno.id == int(alunoId))
    if not a:
        return []
    return list(
        Disciplina.select()
        .join(AlunoDisciplina, on=(AlunoDisciplina.disciplina == Disciplina.id))
        .where(AlunoDisciplina.aluno == a)
        .order_by(Disciplina.id)
    )


@query.field("alunosPorDisciplina")
def resolve_alunos_por_disciplina(*_, disciplinaId: str):
    d = Disciplina.get_or_none(Disciplina.id == int(disciplinaId))
    if not d:
        return []
    return list(
        Aluno.select()
        .join(AlunoDisciplina, on=(AlunoDisciplina.aluno == Aluno.id))
        .where(AlunoDisciplina.disciplina == d)
        .order_by(Aluno.id)
    )


# ----------------------------------
# Matrículas [Mutation]
# ----------------------------------
@mutation.field("matricularAluno")
def resolve_matricular_aluno(*_, alunoId: str, disciplinaId: str) -> bool:
    a = Aluno.get_or_none(Aluno.id == int(alunoId))
    d = Disciplina.get_or_none(Disciplina.id == int(disciplinaId))
    if not a or not d:
        raise ValueError("Aluno ou disciplina inexistente")
    try:
        AlunoDisciplina.create(aluno=a, disciplina=d)
    except IntegrityError:
        raise ValueError("Aluno já matriculado na disciplina")
    return True


@mutation.field("desmatricularAluno")
def resolve_desmatricular_aluno(*_, alunoId: str, disciplinaId: str) -> bool:
    a = Aluno.get_or_none(Aluno.id == int(alunoId))
    d = Disciplina.get_or_none(Disciplina.id == int(disciplinaId))
    if not a or not d:
        return False
    (AlunoDisciplina.delete()
     .where((AlunoDisciplina.aluno == a) & (AlunoDisciplina.disciplina == d))
     .execute())
    return True


# ----------------------------------
# Montagem do Schema e mount GraphQL
# ----------------------------------
aluno_obj = ObjectType("Aluno")
disciplina_obj = ObjectType("Disciplina")
curso_obj = ObjectType("Curso")


# Resolvers dos relacionamentos entre as tabelas
@aluno_obj.field("curso")
def aluno_curso(a: Aluno, *_):
    # quando 'a' for instância de Aluno -> retorna ForeignKeyField (instância ou None)
    return a.curso


@aluno_obj.field("disciplinas")
def aluno_disciplinas(a: Aluno, *_):
    return list(
        Disciplina.select()
        .join(AlunoDisciplina, on=(AlunoDisciplina.disciplina == Disciplina.id))
        .where(AlunoDisciplina.aluno == a)
        .order_by(Disciplina.id)
    )


@disciplina_obj.field("curso")
def disciplina_curso(d: Disciplina, *_):
    return d.curso


@disciplina_obj.field("alunos")
def disciplinas_alunos(d: Disciplina, *_):
    return list(
        Aluno.select()
        .join(AlunoDisciplina, on=(AlunoDisciplina.aluno == Aluno.id))
        .where(AlunoDisciplina.disciplina == d)
        .order_by(Aluno.id)
    )


@curso_obj.field("disciplinas")
def curso_disciplinas(c: Curso, *_):
    return list(Disciplina.select().where(Disciplina.curso == c).order_by(Disciplina.id))


@curso_obj.field("alunos")
def curso_alunos(c: Curso, *_):
    return list(Aluno.select().where(Aluno.curso == c).order_by(Aluno.id))


schema = make_executable_schema(type_defs, [query, mutation, aluno_obj, disciplina_obj, curso_obj, DateTime])

app.mount("/graphql", GraphQL(schema, debug=True))


@app.get("/")
async def root():
    return {"ok": True, "graphql": "/graphql"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app3:app", host="127.0.0.1", port=8000, reload=True)
