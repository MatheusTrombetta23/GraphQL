from __future__ import annotations
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, asdict
from datetime import datetime
from fastapi import FastAPI
from ariadne import (
    QueryType,
    MutationType,
    make_executable_schema,
    graphql_sync,
    load_schema_from_path,
    ObjectType,
)
from ariadne.asgi import GraphQL

#------------------Modelo e DB em memoria --------
@dataclass
class Aluno:    
    id: int
    nome: str
    email: str
    curso: Optional[str]
    criado_em: str
    
#base(DB)
ALUNOS: List[Aluno] = []
_next_id = 1

def _novo_id() -> int:
    global _next_id
    i = _next_id 
    _next_id += 1
    return i

#SDL (Schema Definition Language)

type_defs = """
scalar Datetime

type Aluno{
    id: ID:
    name: String!
    curso: String!
    criado_em:DateTime
}
input NovoAlunoInput{
        name: String!
        email: String!
        curso: String
}
input atualizaAlunoInput{
        name: String
        email: String
        curso: String
}
type Query{
    alunos: [Aluno!]!
    alunoPorID(id: ID!): Aluno
}
type Mutation{
    criarAluno(dados: NovoAlunoInput!): Aluno!
    atualizarAluno(id: ID!, dados: AtualizaAlunoInput!): Aluno!
    removerAluno(id: ID!): Boolean
}
"""

#Resolvers

query = QueryType()
mutation = MutationType()

aluno_obj = ObjectType("Aluno")

@query.field("alunos")
def resolve_alunos(*_) -> List[Dict[str,Any]]:
    return [asdict(a) for a in ALUNOS]

@query.field("alunoPorId")
def resolve_aluno_por_id(*_, id: str):
    alvo = next((a for a in ALUNOS if str(a.id) == str(id)), None)
    return asdict(alvo) if alvo else None

@mutation.field("criarAluno")
def resolve_criar_aluno(*_, dados: Dict[str, Any]):
    _validar_novo(dados)
    aluno = Aluno(
        id=_novo_id(),
        nome    = dados["nome"].strip(),
        email   = dados["email"].strip().lower(),
        curso   = dados.get("curso"),
        criado_em= datetime.utcnow().isoformat() + "Z",
    )
    ALUNOS.append(aluno)
    return asdict(aluno)
    
@mutation.field("atualizarAluno")
def resolve_atualizar_aluno(*_, id: str, dados: Dict[str, Any]):
    idx = _index_por_id(id)
    a = ALUNOS[idx]
    
    if "nome" in dados and dados["nome"]:
        a.nome = dados["nome"].strip()
    
    if "email" in dados and dados["email"]:
        _validar_email(dados["email"])
        a.email = dados["email"].strip().lower()
        
    if "curso" in dados:
        a.curso = dados["curso"]
    return asdict(a)

@mutation.field("removerAluno")
def resolve_remover_aluno(*_, id: str) -> bool:
    idx = _index_por_id(id)
    ALUNOS.pop(idx)
    return True
    
#Helpers de validação
def _validar_novo(dados: Dict[str, Any]):
    if not dados.get("nome") or not  dados.get("email"):
        raise ValueError("'nome' e 'email' são obrigatórios")
    _validar_email(dados["email"])
    #para impedir email duplicado
    email = dados["email"].strip().lower()
    
    if any(a.email == email for a in ALUNOS):
        raise ValueError("email já encontrado")

def _validar_email(email: str):
    email = email.strip()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("Email inválido")

def _index_por_id(id_: str) -> int:
    for i, a in enumerate(ALUNOS):
        if str(a.id) == str(id_):
            return i
    raise ValueError(f"Aluno id={id_} não encontrado")

#Schema e App ASGI (FASTAPI + Ariadne)
from ariadne import ScalarType

DateTime = ScalarType("DateTime")

@DateTime.serializer
def serialize_datetime(value):
    return value

schema = make_executable_schema(type_defs, [query, mutation, aluno_obj, DateTime])

app = FastAPI(title="GraphQL - Cadastro de Alunos")
app.mount("/graphql", GraphQL(schema, debug=True))

@app.get("/")
async def root():
    return {"OK": True, "graphql": "/graphql"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
print("Teste 2222")