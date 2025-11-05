#App com GraphQL

from __future__         import annotations
from typing             import Dict, Any, List, Optional
from datetime           import datetime, timezone
from fastapi            import FastAPI
from ariadne.asgi       import GraphQL

from playhouse.shortcuts import model_to_dict

from ariadne import(
     QueryType,
     MutationType,
     ObjectType,
     make_executable_schema,
     ScalarType
)

from peewee import(
    SqliteDatabase,
    Model,
    AutoField, 
    CharField,
    DateTimeField,
    IntegrityError
)

##--------------------------------------
## Banco de Dados
##--------------------------------------
DB = SqliteDatabase(
    "alunos.db",
    pragmas={
        "journal_mode": "wal", #ativa o modo de registro de transações
        "foreign_keys": 1,     #permite o uso de chaves estrangeiras
        "synchronous": 1       #controla o sincronismo dos dados da memoria com o disco
    },
    check_same_thread=False,
)

##--------------------------------------
## Classes (Models)
##--------------------------------------
class BaseModel(Model):
    class Meta:
        database = DB

class Aluno(BaseModel):
    id = AutoField() #permite gerar o ID incremental automaticamente(autoincrement do SQL)
    nome = CharField()
    email = CharField(unique=True)
    curso = CharField(null=True)
    criado_em = DateTimeField(default=lambda: datetime.now(timezone.utc))
    
##--------------------------------------
## Fast API lifecycle (Inicialização)
##--------------------------------------
app = FastAPI(title="GraphQL com ORM pewee e SQLite")

@app.on_event("startup")
def on_startup():
    DB.connect(reuse_if_open=True)
    DB.create_tables([Aluno])
    
@app.on_event("shutdown")
def on_shutdown():
    if not DB.is_closed():
        DB.close()

#--------------------------------
#SDL (Schema Definition Language)
#--------------------------------

type_defs = """
scalar DateTime

type Aluno{
    id: ID!
    nome: String!
    email: String!
    curso: String
    criado_em: DateTime
}
input NovoAlunoInput{
        nome: String!
        email: String!
        curso: String
}
input AtualizaAlunoInput{
        nome: String
        email: String
        curso: String
}
type Query{
    alunos: [Aluno!]!
    alunoPorId(id: ID!): Aluno
}

type Mutation{
    criarAluno(dados: NovoAlunoInput!): Aluno!
    atualizarAluno(id: ID!, dados: AtualizaAlunoInput!): Aluno!
    removerAluno(id: ID!): Boolean
}
"""

#--------------------------------
#Scalars
#--------------------------------
DateTime = ScalarType("DateTime")
@DateTime.serializer
def serialize_datetime(value):
    # aceita datetime e string no charset ISO 8601
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return str(value)
    return str(value)

#--------------------------------
# Resolvers
#--------------------------------
query = QueryType()
mutation = MutationType()

@query.field("alunos")
def resolve_alunos(*_):
    return [model_to_dict(a) for a in Aluno.select().order_by(Aluno.id)]

@query.field("alunoPorId")
def resolve_aluno_por_id(* , id: str):
    try:
        a = Aluno.get_by_id(int(id))
    except Exception:
        return None
    
    return model_to_dict(a)
@mutation.field("criarAluno")
def resolve_criar_aluno(*, dados: Dict[str, Any]):
    nome = (dados.get("nome") or "").strip()
    email = (dados.get("email") or "").strip().lower()
    curso = dados.get("curso")

    if not nome or not email:
        raise ValueError("'nome' e 'email' são obrigatorios")
    try:
        a = Aluno.create(nome=nome, email=email, curso=curso)
    except IntegrityError:
        raise ValueError("E-mail já cadastrado")
    return model_to_dict(a)
    return model_to_dict(a)
@mutation.field("atualizarAluno")
def resolve_atualizar_aluno(*, id: str, dados: Dict[str, Any]):
    try:
        a = Aluno.get_by_id(int(id))
    except Exception:
        raise ValueError(f"Aluno id={id} não encontrado")
    
    if dados.get("nome"):
        a.nome = dados["nome"].strip()
    
    if dados.get("email"):
        novo_email = dados["email"].strip().lower()
        if novo_email != a.email and Aluno.select().where(Aluno.email == novo_email).exists():
            raise ValueError("E-mail já cadastrado")
        a.email = novo_email
    if "curso" in dados:
        a.curso = dados["curso"]
        
    a.save()
    return model_to_dict(a)
    return model_to_dict(a)
@mutation.field("removerAluno")
def resolve_remover_aluno(*, id: str) -> bool:
    try:
        a = Aluno.get_by_id(int(id))
    except Exception:
        raise ValueError(f"Aluno id={id} não encontrado")
    a.delete_instance()
    return True
    a.delete_instance()
    return True

#----------------------------------
# Montagem do Schema e nota GraphQL
#####--------from ariadne import ObjectType

aluno_obj = ObjectType("Aluno")
schema = make_executable_schema(type_defs,[query, mutation, aluno_obj, DateTime])

app.mount("/graphql", GraphQL(schema, debug=True))

@app.get("/")
async def root():
    return {"ok":True, "graphql": "/graphql"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app2:app", host="localhost", port=8000, reload=True)