import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

# Criando/setando um banco de dados
DB_PATH = Path(__file__).parent /"banco_de_dados.db"

#===============================================================================
# CONEXÃO COM BANCO DE DADOS
#===============================================================================
def _conectar() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)

    #----Configurações----------------------------------------------------------

    # Faz com que cada linha retornada pelo banco seja um dicionário e não uma array;
    conn.row_factory = sqlite3.Row
    # Para o sqlite não ignorar as retriçoes de chave estrangeira
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


#===============================================================================
# CRIAÇÃO DO BANCO DE DADOS
#===============================================================================

def inicializar_banco() -> None:
    # O 'closing' garante o conn.close e o 'with' garante a transação
    with closing(_conectar()) as conn:

        # Criando as tabelas do banco de dados
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS Pessoas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS Recursos_de_Pagamento (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titular INTEGER NOT NULL REFERENCES Pessoas(id),
                recurso TEXT NOT NULL, 
                tipo TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS Transacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,                
                operador INTEGER NOT NULL REFERENCES Pessoas(id),
                descricao TEXT NOT NULL, 
                data DATE NOT NULL,
                valor REAL NOT NULL CHECK(valor > 0),
                tipo TEXT NOT NULL CHECK(tipo IN ('Receita', 'Despesa'))
            );

            CREATE TABLE IF NOT EXISTS Despesas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transacao INTEGER NOT NULL REFERENCES Transacoes(id),
                forma_pagamento INTEGER NOT NULL REFERENCES Recursos_de_Pagamento(id),
                tipo TEXT NOT NULL DEFAULT 'à vista' CHECK(tipo IN ('à vista', 'financiada')),
                total_parcelas INTEGER NOT NULL DEFAULT 1 CHECK(total_parcelas > 0),
                parcelas_pagas INTEGER NOT NULL DEFAULT 1 CHECK(parcelas_pagas >= 0 And parcelas_pagas <= total_parcelas),
                quitado INTEGER NOT NULL DEFAULT 0 CHECK(quitado IN (0, 1)),                
                relevancia TEXT NOT NULL DEFAULT 'pontual' CHECK(relevancia IN ('pontual', 'essencial', 'temporaria')),
                classificacao TEXT NOT NULL DEFAULT 'outros' CHECK(classificacao IN ('outros', 'lazer', 'vestuário', 'alimentação', 'transporte', 'estudo', 'doação'))
            );

            CREATE TABLE IF NOT EXISTS Receitas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transacao INTEGER NOT NULL REFERENCES Transacoes(id),
                frequencia TEXT NOT NULL DEFAULT 'recorrente' CHECK(frequencia IN ('recorrente', 'extra', 'pontual')),
                recebido_em TEXT NOT NULL,
                recorrencia INTEGER NOT NULL DEFAULT 0 CHECK(recorrencia IN (0,1))
            );
            """)  


#======================================================================================================================
# Funções auxiliares do CRUD de tabelas
#======================================================================================================================
def _tratar_filtro_operador(
        operador: str | list[str] | tuple[str, ...] | None,
        tabela_chamadora: str
)-> tuple[bool, list[int]] | None:
        
    """
    Descrição:
        Valida o filtro de operador e converte o nome de operadores em IDs da tabela Pessoa.
    
    Retorno:
        Tupla (valido, ids)        
        - (True, [ids ...]) quando há IDs válidos para filtrar;
        - (False, None) quando o filtro foi informado, mas todos foram invalidados e a função chamadora deve se encerrar.
        - None quando nenhum valor de operador for informado e função chamadora deva continuar.

    Dependências:
        *procurar_pessoa()
    """

    # caso o operador não seja informado na função chamadora
    if operador is None:
        return None

    if isinstance(operador, str):
        lista_operadores = [operador]
    elif isinstance(operador, (tuple, list)):
        lista_operadores = list(operador)
    else:
        print(f"<{tabela_chamadora}>: O tipo de operador é inválido!")
        return (False, None)

    # Filtra apenas strings válidas e não vazias
    valores_validos = [nome.strip() for nome in lista_operadores if isinstance(nome, str) and nome.strip()]

    # Caso valores_validos for vazio
    if not valores_validos:
        print(f"<{tabela_chamadora}>: Operador(es) informado(s) são vazios ou inválidos!")
        return (False, None)
    
    # Verifa se operador esta cadastrado na tabela pessoa e armazena o id
    pessoas_id = []
    for nome in valores_validos:
        pessoa = procurar_pessoa(nome)
        if pessoa is not None:
            pessoas_id.append(pessoa["id"])
        else:
            print(f"<{tabela_chamadora}>: Operador '{nome}' não está cadastrado na tabela Pessoas!")

    if not pessoas_id:
        print(f"<{tabela_chamadora}>: Nenhum operador informado está cadastrado na tabela Pessoas.")
        return (False, None)

    return (True, pessoas_id)


#======================================================================================================================
# CRUD - Pessoas
#======================================================================================================================
         
def criar_pessoa(
    nome: str
) -> None:
    
    with closing(_conectar()) as conn:
        conn.execute(
            "INSERT INTO Pessoas (nome) VALUES (?)",
            (nome.strip(),)
        )
        conn.commit()


def procurar_pessoa(pessoa_nome: str) -> dict | None:

    with closing(_conectar()) as conn:
        resposta = conn.execute(
            "SELECT id, nome FROM Pessoas WHERE nome = ?", 
            (pessoa_nome.strip(),)
        ).fetchone()
        
    return dict(resposta) if resposta else None


def listar_pessoas() -> list[dict]:

    with closing(_conectar()) as conn:

        resposta = [
            dict(r) 
            for r in conn.execute("SELECT * FROM Pessoas ORDER BY nome").fetchall()
        ]

    return resposta


def editar_pessoa(pessoa_id: int, novo_nome: str ) -> None:
    with closing(_conectar()) as conn:
        conn.execute(
            "UPDATE Pessoas SET nome = ? WHERE id = ?",
            (novo_nome, pessoa_id),
        )
        conn.commit()


def deletar_pessoa(pessoa_id: int) -> bool :
    "Retorna True se deletou com sucesso ou False se houver impedimento por chave estrangeira"
    try:         
        with closing(_conectar()) as conn:
            cursor = conn.execute(
                "DELETE FROM Pessoas WHERE id = ?",
                (pessoa_id,)
            )
            conn.commit() # necessário para salvar a remoção no arquivo .db
            
            # Retorna True se algum registro foi realmente afetado/deletado
            return cursor.rowcount > 0

    except sqlite3.IntegrityError:
        print(f"Não é possível deletar a pessoa ID {pessoa_id} pois ela possui registros vinculados.")
        return False


#=======================================================================================================================
# CRUD - Recursos_de_Pagamento
#=======================================================================================================================

def criar_recurso_pagamento(
    pessoa_nome: str, 
    recurso: str, 
    tipo: str
) -> int | None:
    pessoa = procurar_pessoa(pessoa_nome.strip())

    if pessoa:
        with closing(_conectar()) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO Recursos_de_Pagamento (titular, recurso, tipo) VALUES (?, ?, ?)",
                (pessoa['id'], recurso.strip(), tipo.strip())
            )
            conn.commit()
            print(f"Recurso {recurso} cadastrado com sucesso para o titular {pessoa_nome}.") 
            return cursor.lastrowid
    else:
        print(f"<Recursos_de Pagamento>: pessoa {pessoa_nome} não está cadastrada na tabela Pessoa!")
        return None


def procurar_recurso_pagamento(id: int) -> dict | None:
    """
    Descrição: 
        Função que retorna um registro na tabela de 'Recursos de Pagamento' com base no ID fornecido pelo usuário, caso
        haja algum registro com o ID informado.

    Depências:
        * _conectar()
    """
    query = """
        SELECT *
        FROM Recursos_de_Pagamento
        WHERE id = ?
    """
    params = (id,)

    with closing(_conectar()) as conn:
        cursor = conn.cursor()
        resposta = cursor.execute(query, params).fetchone()

        return dict(resposta) if resposta else None


def listar_recursos_pagamento() -> list[dict]:

    with closing(_conectar()) as conn:
        query = """
            SELECT 
                rp.id,
                p.nome AS titular,
                rp.tipo,
                rp.recurso
            FROM Recursos_de_Pagamento rp
            JOIN Pessoas p ON rp.titular = p.id
        """

        resposta = [
            dict(r) 
            for r in conn.execute(query).fetchall()
        ]
    return resposta



def editar_recurso_pagamento(
    recurso_pagamento_id: int,
    recurso_pagamento_titular: str = None,
    recurso_pagamento_recurso: str = None,
    recurso_pagamento_tipo: str = None 
) -> bool:
    Campos_para_atualizar = []
    params = []

    if recurso_pagamento_titular != None:

        # Se o titular foi informado, valida e converte para ID
        pessoa = procurar_pessoa(recurso_pagamento_titular)
        if not pessoa:
            print(f"Titular {recurso_pagamento_titular} não cadastrado na tabela Pessoa.")
            return False

        Campos_para_atualizar.append("titular = ?")
        params.append(pessoa["id"])
    
    # Se o recurso foi informado, é acrescentado à lista de alterações 
    if recurso_pagamento_recurso != None:
        Campos_para_atualizar.append("recurso = ?")
        params.append(recurso_pagamento_recurso)

    # Se o tipo foi informado, ele será colocado na query para alteração de valor
    if recurso_pagamento_tipo != None:
        Campos_para_atualizar.append("tipo = ?")
        params.append(recurso_pagamento_tipo)

    # Se nenhum campo for informado, encerra-se a função
    if not Campos_para_atualizar:
        print("Nenhum campo foi fornecido para atualização.")
        return False

    # Adiciona o ID no final dos parâmetros (pra a cláusula WHERE)
    params.append(recurso_pagamento_id)

    # Criando a query para atualizar os campos modificados
    query = f"""
        UPDATE Recursos_de_Pagamento
        SET {", ".join(Campos_para_atualizar)}
        WHERE id = ?
    """

    with closing(_conectar()) as conn:
        conn.execute(query, tuple(params))
        conn.commit()

    return True



def deletar_recurso_pagamento(recurso_pagamento_id) -> bool:
    "Retorna True se deletou com sucesso ou False se houve impedimento por chave estrangeira"
    try:
        with closing(_conectar()) as conn:
            cursor = conn.execute(
                """
                    DELETE FROM Recursos_de_Pagamento
                    WHERE  id = ?
                """,
                (recurso_pagamento_id,)
            )
            conn.commit()
            return cursor.rowcount > 0

    except sqlite3.IntegrityError:
        print(f"Não é possivel deletar recurso_pagamento ID {recurso_pagamento_id}, pois ela possui registros vinculados.")
        return False



#=======================================================================================================================
# CRUD - Transacoes
#=======================================================================================================================

def criar_transacao(
    operador: str, 
    descricao: str,
    data: date | str, 
    valor: float, 
    tipo: str
) -> int | None :
    #verifica se data é uma string ou objeto date, caso seja string, converte para date
    if isinstance(data, str):
        data = date.fromisoformat(data)
        
    # Verificar se o operador esta cadastrado na tabela Pessoa
    pessoa = procurar_pessoa(operador.strip())

    if pessoa:
        with closing(_conectar()) as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                    INSERT INTO Transacoes (operador,descricao, data, valor, tipo)
                    VALUES(?, ?, ?, ?, ?)
                """,
                (pessoa["id"],descricao.strip(), data.isoformat(), valor, tipo.strip()) #parametro tipo tem restrição (Receita e Despesa)
            )
            conn.commit()
            return cursor.lastrowid
        
    else:
        print(f"Operador {operador} não cadastrado na Tabela Pessoas.")
        return None


def procurar_transacao(id: int) -> dict | None:
    with closing(_conectar()) as conn:
        transacao = conn.execute("""
            SELECT * 
            FROM Transacoes
            WHERE id = ?
        """,
        (id,)        
        ).fetchone()
        return dict(transacao) if transacao else None

    
def listar_transacoes(
    operador: str | None = None,
    descricao: str | None = None,
    data_inicial: date | str | None = None,
    data_final: date | str | None = None,
    valor: float | None = None,
    tipo: str | None = None           
) -> list[dict]:
    adicionar_filtro = []
    params =[]

    # Verificando a entrada de data_inicial e data_final e convertendo, quando for preciso, para obj date
    if isinstance(data_inicial, str):
        data_inicial = date.fromisoformat(data_inicial)

    if isinstance(data_final, str):
        data_final = date.fromisoformat(data_final)

    # tratando a entrada operador
    if operador :
        pessoa = procurar_pessoa(operador.strip())

        if pessoa:
            adicionar_filtro.append("t.operador = ?")
            params.append(pessoa["id"])
        else: 
            print(f"Operador {operador.strip()} não está cadastrado na tabela Pessoas.")
            return []

    # Tratando entrada descricao
    if descricao:
        adicionar_filtro.append("t.descricao = ?")
        params.append(descricao)

    # Tratando entrada tipo
    if tipo:
        adicionar_filtro.append("t.tipo = ?")
        params.append(tipo)

    # Tratando as entradas de data
    if data_inicial and data_final:  
        if data_inicial != data_final:
            adicionar_filtro.append("t.data >= ?")
            params.append(data_inicial)

            adicionar_filtro.append("t.data <= ?")
            params.append(data_final)

        elif data_inicial == data_final:
            adicionar_filtro.append("t.data = ?")
            params.append(data_inicial)
    elif data_inicial:
        adicionar_filtro.append("t.data >= ?")
        params.append(data_inicial)
    elif data_final:
        adicionar_filtro.append("t.data <= ?")
        params.append(data_final)          

    # Tratando a entrada de valor
    if valor:
        adicionar_filtro.append("t.valor = ?")
        params.append(valor)

    # Caso nenhum filtro seja colocado
    #if not adicionar_filtro:
    #    print("Você não adicionou nenhum filtro.")
    #    return []

    #criando a conexão e a query de pesquisa
    with closing(_conectar()) as conn:

        if adicionar_filtro:
            respostas = conn.execute(f"""
                SELECT 
                    t.id,
                    p.nome AS operador,
                    t.descricao,
                    t.data,
                    t.valor,
                    t.tipo
                FROM Transacoes t
                JOIN Pessoas p ON t.operador = p.id
                WHERE {" AND ".join(adicionar_filtro)}
                ORDER BY t.data,
                    p.nome
            """,
            params,
        
            ).fetchall()
            return [dict(r) for r in respostas]
        else:
            respostas = conn.execute(f"""
                SELECT 
                    t.id,
                    p.nome AS operador,
                    t.descricao,
                    t.data,
                    t.valor,
                    t.tipo
                FROM Transacoes t
                JOIN Pessoas p ON t.operador = p.id
                ORDER BY t.data,
                    p.nome
            """).fetchall()
            return [dict(r) for r in respostas]


def editar_transacao(
    id: int,
    operador: str | None = None,
    descricao: str | None = None,
    data: date | str | None = None,
    valor: float | None = None,
    tipo: str | None = None     
 ) -> bool:
    """
    Descrição:
        Edita uma transação com referência no id informado, alterando os valores de campos informados na chamada de função.
        
    Dependências:
        *_conectar()
        *procurar_transacao()
        *procurar_pessoa()
    """

    # Verifica se a transação existe
    if procurar_transacao(id) is None:
        print(f"<Transacoes>: Não existe a transação de ID {id}.")
        return False

    # Caso o operador seja informado, verifica se ele esta cadastrado na tabela pessoa
    operador_id = None
    if operador is not None:
        pessoa = procurar_pessoa(operador.strip())
        if pessoa is None:
            print(f"<Transacoes>: Operador {operador} não está cadastrado na tabela Pessoas")
            return False
        else:
            operador_id = pessoa["id"]

    # Caso a data seja informada, verifica se ela esta no formato correto
    if isinstance(data, str):
        try:
            data = date.fromisoformat(data.strip())
        except ValueError:
            print(f"<Transacoes>: Data inválida '{data}'. Use o formato YYYY-MM-DD.")
            return False

    atributos_transacao = {
       'operador': operador_id,
       'descricao': descricao,
       'data': data,
       'valor': valor,
       'tipo': tipo 
    }

    campos_atualizar_transacao = [campo for campo, entrada in atributos_transacao.items() if entrada is not None]
    params_transacao = [atributos_transacao[campo] for campo in campos_atualizar_transacao]
    params_transacao.append(id)
    campos_atualizar_transacao_query = [f"{campo} = ?" for campo in campos_atualizar_transacao]

    query_transacao = f"""
        UPDATE Transacoes
        SET {" , ".join(campos_atualizar_transacao_query)}
        WHERE id = ?
    """
    
    if campos_atualizar_transacao != []:
        try:
            with closing(_conectar()) as conn:
                cursor = conn.cursor()
                cursor.execute(query_transacao, params_transacao)
                conn.commit()
                return cursor.rowcount > 0
        except sqlite3.Error as erro:
            print(f"<Transacoes>: Erro ao atualizar tansação ID {id}: {erro}")
            return False
    else:
        print("<Transacoes>: Nenhum campo foi informado.")
        return True
    

def deletar_transacao(id:int) -> bool:
    "Retorna True se deletou com sucesso ou False se houve impedimento por chave estrangeira"
    try:
        with closing(_conectar()) as conn:
            cursor = conn.execute("""
                DELETE FROM Transacoes 
                WHERE id = ?
                """,
                (id,)

            )
            conn.commit() 
            return cursor.rowcount > 0
    except sqlite3.IntegrityError:
        print(f"Não é possível deletar a transação de ID {id}, pois ela possui registros vinculados")
        return False


#=======================================================================================================================
# CRUD - Receitas
#=======================================================================================================================
def criar_receita(
        data: date | str,
        operador: str,
        descricao: str,
        valor: float,
        recebido_em: str,
        frequencia: str,
        recorrencia: bool
) -> int | None:
    # Criando a transação ao qual ele correnponde
    id_transacao = criar_transacao(operador,descricao,data,valor, "Receita")

    if id_transacao:
        with closing(_conectar()) as conn:
            cursor = conn.cursor()
            cursor.execute("""
                    INSERT INTO Receitas (transacao, frequencia, recebido_em, recorrencia)
                    VALUES (?, ?, ?, ?)
                """,
                (id_transacao, frequencia, recebido_em, recorrencia)            
            )
            conn.commit()
            
            print(f"Despesa vinculada a transacao de id {id_transacao} criada com sucesso.")
            # retorna o id da despesa criada
            return cursor.lastrowid
        
    else:        
        return None
    

def procurar_receita(id: int) -> dict | None:
    
    with closing(_conectar()) as conn:
        cursor = conn.cursor()
        resposta = cursor.execute("""
                SELECT 
                    r.id,
                    r.transacao,
                    t.data,
                    p.nome,
                    t.descricao,
                    t.valor,
                    r.recebido_em,
                    r.frequencia,
                    r.recorrencia                    
                FROM Receitas r
                JOIN Transacoes t ON transacao = t.id
                JOIN Pessoas p ON t.operador = p.id                    
                WHERE r.id = ?
            """,
            (id,)
        ).fetchone()
        return dict(resposta) if resposta else None
    

def editar_receita(
    id: int,
    data: date | None= None,
    operador: str | None= None,
    descricao: str| None= None,
    valor: float | None= None,
    recebido_em: str | None= None,
    frequencia: str | None= None,
    recorrencia: bool | None= None
) -> bool:
    #verficações
    # Verifica se a receita com o id informado existe
    receita = procurar_receita(id)    
    if not receita:
        print(f"Receita com ID {id} não existe. <Receitas>")
        return False
    
    # No caso do operador ser informado, verifica se ele esta cadastrado na tabela 'Pessoas'.
    pessoa: dict | None = None
    if operador is not None:
        pessoa = procurar_pessoa(operador)
        if pessoa is  None:
            print(f"O operador {operador} não está cadastrado na tabela de pessoas. <Receitas>")
            return False        

    atributos_receita = {          
        'recebido_em': recebido_em, 
        'frequencia': frequencia, 
        'recorrencia': recorrencia,        
    }

    atributos_transacao ={
        'id': receita["transacao"],
        'data' : data,
        'operador': operador, 
        'descricao': descricao,
        'valor': valor,
    }

    campos_atualizar_receita = [campo for campo, entrada in atributos_receita.items() if entrada is not None]
    params_receita = [atributos_receita[campo] for campo in campos_atualizar_receita]
    params_receita.append(id)
    campos_atualizar_receita_formatada = [f"{campo} = ?" for campo in campos_atualizar_receita]
    print(campos_atualizar_receita_formatada , " " , params_receita) # verficação

    query_receita = f"""
        UPDATE Receitas 
        SET {" , ".join(campos_atualizar_receita_formatada)}
        WHERE id = ?
    """    

    # atualizando atributos de receita
    with closing(_conectar()) as conn:
        cursor = conn.cursor()
        cursor.execute(query_receita, params_receita)
        conn.commit()

    #atualizando atributos de transação
    editar_transacao(**atributos_transacao)

    return True


def listar_receitas(
    # Parâmetros da tabela 'Transacoes'
    operador: str | None = None,
    descricao: str | None = None,
    data_inicial: date | str | None = None,
    data_final: date | str | None = None,
    valor: float | None = None,
    # Parâmetros da tabela 'Receitas'
    frequencia: str | None = None,
    recebido_em: str | None = None,
    recorrencia: bool | None = None,        
) -> list[dict]:
    
    """
    Descrição:
        Esta função retorna receita com base nos parâmetros inseridos ou todos os registros se nenhum parâmetro for 
        adicionado.

    Dependências:
        * _conectar()
        * procurar_pessoa()
    """

    # quando informada, convertendo os parâmetros de data para um obj date
    if isinstance(data_inicial, str):
        data_inicial = date.fromisoformat(data_inicial)

    if isinstance(data_final, str):
        data_final = date.fromisoformat(data_final)

    # Caso o operador seja informado, verifica se ele esta cadastrado na tabela 'Pessoas'
    pessoa_id = None

    if operador is not None:
        pessoa= procurar_pessoa(operador)
        if pessoa:
            pessoa_id= pessoa["id"]            
            
        else:
            print(f"<Receitas>: O operador {operador} não esta cadastrado na tabela 'Pessoas'.")  
            return []

    parametros_pesquisa_receita = {
        'r.frequencia': frequencia,
        'r.recebido_em': recebido_em,
        'r.recorrencia': recorrencia
    }

    parametros_pesquisa_transacao = {
        't.operador': pessoa_id,
        't.descricao': descricao,
        't.valor': valor,
        't.tipo': 'Receita' # setado apenas para Receita, pois queremos só registros de receita
    }

    # Verificando os parâmetros de entrada da tabela Receitas e fazendo o seu tratamento
    filtros_receita = [campo for campo, entrada in parametros_pesquisa_receita.items() if entrada is not None]
    params_receita = [parametros_pesquisa_receita[campo] for campo in filtros_receita]
    filtros_receita_query = [f"{campo} = ?" for campo in filtros_receita]
   
    # Verificando os parâmetros de entrada da tabela Transacoes e fazendo o seu tratamento 
    filtros_transacao = [campo for campo, entrada in parametros_pesquisa_transacao.items() if entrada is not None]
    params_transacao = [parametros_pesquisa_transacao[campo] for campo in filtros_transacao] 
    filtros_transacao_query =[f"{campo} = ?" for campo in filtros_transacao]     
    
    # Unido todos os filtros e parâmetros de receita e transação
    todos_filtros = filtros_receita_query + filtros_transacao_query
    todos_params = params_receita + params_transacao

    # Tratando a entrada de datas e atualizando todos_filtros e todos_params
    if data_inicial and data_final:
        if data_inicial != data_final:
            todos_filtros.append("t.data >= ?")
            todos_filtros.append("t.data <= ?")
            todos_params.append(data_inicial)
            todos_params.append(data_final)
        else:
            todos_filtros.append("t.data = ?")
            todos_params.append(data_inicial)

    elif data_inicial:
        todos_filtros.append("t.data >= ?")
        todos_params.append(data_inicial)
    elif data_final:
        todos_filtros.append("t.data <= ?")
        todos_params.append(data_final)

    # Query para buscas
    query = f"""
        SELECT 
            r.id,
            r.transacao,
            t.data,
            p.nome,
            t.descricao,
            t.valor,
            r.recebido_em,
            r.frequencia,
            r.recorrencia
        FROM Receitas r
        JOIN Transacoes t ON r.transacao = t.id
        JOIN Pessoas p ON t.operador = p.id        
    """    

    if todos_filtros:
        query += " WHERE " + " AND ".join(todos_filtros)

    # Ordenar a pesquisa
    query += " ORDER BY t.data, p.nome"
    
    #realizando a consulta ao banco de dados
    with closing(_conectar()) as conn:
        cursor = conn.cursor()
        resposta = cursor.execute(query, todos_params).fetchall()

    return [dict(r) for r in resposta]


def deletar_receita(id: int) -> bool:
    """
    Descrição:
        Função que apaga do banco de dados um registro de receita especificada pelo ID, juntamente com a transação que está
        ligada a ela, uma vez que para cada receita há uma transação exclusiva e vice-versa.

    Dependências:
        * _conectar() 
        * procurar_receita()                  
    """

    # Verifica se existe algum registro com o Id informado, caso positivo armazena o id da transação ligada a ela.
    receita = procurar_receita(id)
    transacao_id: int = None
    if receita is not None:
       transacao_id = receita["transacao"]

    else:
        print(f"<Receitas>: Não existe receita com ID {id}.")
        return False

    query_deletar_receita = """
        DELETE FROM Receitas
        WHERE id = ?       
    """

    query_deletar_transacao = """
        DELETE FROM Transacoes
        WHERE id = ?
    """
    

    try: 
        with closing(_conectar()) as conn:
            cursor = conn.cursor()

            cursor.execute(query_deletar_receita, (id,)) 
            cursor.execute(query_deletar_transacao, (transacao_id,))
            conn.commit()

            return cursor.rowcount > 0
        
    except sqlite3.IntegrityError:
        print(f"<Receitas>: Não é possível deletar a receita ID {id}, pois ela possui registros vinculados.")

        return False


#=======================================================================================================================
# CRUD - Despesas
#=======================================================================================================================
def criar_despesa(
    # Atributos de transação
    operador: str,
    descricao: str,
    data: date | str ,
    valor: float,

    # Atributos de despesa
    forma_pagamento: int, #id do registro da tabela Recursos_de_Pagamento
    tipo: str,
    total_parcelas: int | None = 1, # total_parcelas deve ser >= a 1
    parcelas_pagas: int | None = 0,
    quitado: bool | None = False,
    relevancia: str | None = 'pontual',
    classificacao: str | None = 'outros',
) -> int | None:
    """
    Descrição: 
        Função que cria um resgistro na tabela Despesas juntamente com um registro de transação na tabela Transacoes, o 
        qual está vinculada a despesa.

    Dependências:
        * _conectar()
        * criar_transacao()
    """
    #tratando a entrada de data
    if isinstance(data, str):
        data = date.fromisoformat(data)


    # verificações: operador e forma_de_pagamento
    pessoa = procurar_pessoa(operador)
    recursos_de_pagamento = procurar_recurso_pagamento(forma_pagamento)    
    if not pessoa:
        print(f"<Despesas>: O operador {operador} não está cadastrado na tabela 'Pessoas'.")
        return None

    if not recursos_de_pagamento:
        print(f"<Despesas>: O ID {forma_pagamento} não possui registro na tabela 'Recursos_de_Pagamento'.")
        return None

    # Cria a transação e armazenar o id para vinculá-lo a despesa
    atributos_valores_transacao ={
        "operador": operador,
        "descricao": descricao,
        "data": data,
        "valor": valor,
        "tipo": "Despesa"
    }
    id_transacao = criar_transacao(**atributos_valores_transacao)

    if not id_transacao:
        print("<Despesas>: Falha ao criar o registro na tabela 'Transacoes'")
        return None

    # Criar registro na tabela 'Despesas'
    atributos_valores_despesa = {
        "transacao": id_transacao,
        "forma_pagamento": forma_pagamento,
        "tipo": tipo,
        "total_parcelas": total_parcelas,
        "parcelas_pagas": parcelas_pagas,
        "quitado": quitado,
        "relevancia": relevancia,
        "classificacao": classificacao,
    }

    atributos_despesa = list(atributos_valores_despesa.keys())
    valores_despesa = list(atributos_valores_despesa.values())

    query = f"""
        INSERT INTO Despesas ({", ".join(atributos_despesa)})
        VALUES ({" , ".join(['?' for chave in atributos_despesa])})
    """

    with closing(_conectar()) as conn:
        cursor = conn.cursor()
        cursor.execute(query, valores_despesa)
        conn.commit()
        return cursor.lastrowid

def procurar_despesa(id: int) -> dict | None:
    """
    Descrição: 
        Procurar um despesa com base no id informado pelo usuário.

    Dependências:
        _conectar()
    """

    query = """
        SELECT
            d.id,
            d.transacao,
            d.forma_pagamento AS recurso_pagamento_id,
            t.data,
            p.nome,
            t.descricao,
            t.valor,
            rp.recurso AS forma_pagamento,
            d.tipo,
            d.total_parcelas,
            d.parcelas_pagas,
            d.quitado,
            d.relevancia,
            d.classificacao
        FROM Despesas d
        JOIN Transacoes t ON d.transacao = t.id
        JOIN Pessoas p ON t.operador = p.id
        JOIN Recursos_de_Pagamento rp ON d.forma_pagamento = rp.id
        WHERE d.id = ?
    """

    with closing(_conectar()) as conn:
        cursor = conn.cursor()
        resposta = cursor.execute(query, (id,)).fetchone()
        return dict(resposta) if resposta else None

def editar_despesa(
    id: int,
    data: date | str | None = None,
    operador: str | None = None,
    descricao: str | None = None,
    valor: float | None = None,
    forma_pagamento: int | None = None,
    tipo: str | None = None,
    total_parcelas: int | None = None,
    parcelas_pagas: int | None = None,
    quitado: int | None = None,
    relevancia: str | None = None,
    classificacao: str | None = None,    
)-> bool:
    """
    Descrição:
        Com base no id fornecido pelo usuário e os valores de atributos informados, a função edita a despesa referênciada.
    Dependência:
        *conectar()
        *procurar_despesa()
        *procurar_pessoa()
        *procurar_recurso_pagamento()
        *editar_transacao()
    """
    # verifica se a despesa existe
    despesa = procurar_despesa(id)
    if despesa is None:
        print(f"<Despesas>: Despesa com ID {id} não existe")
        return False

    # Verifica se operador existe e trata o resultado, caso ele seja informado.
    if operador is not None:
        if procurar_pessoa(operador.strip()) is None:
            print(f"<Despesas>: Operador {operador} não esta cadastrado na tabela Pessoas.")
            return False

    # Verifica se a forma_pagamento existe, caso ele seja informado
    if forma_pagamento is not None:
        if procurar_recurso_pagamento(forma_pagamento) is None:
            print(f"<Despesas>: A forma_pagamento {forma_pagamento} não esta cadastrado na tabela Recursos_de_Pagamento.")
            return False

    atributos_despesa = {
        "forma_pagamento": forma_pagamento,
        "tipo": tipo,
        "total_parcelas": total_parcelas,
        "parcelas_pagas": parcelas_pagas,
        "quitado": quitado,
        "relevancia": relevancia,
        "classificacao": classificacao,
    }

    # Tratando a entrada de data
    if isinstance(data, str):
        try:
            data = date.fromisoformat(data)
        except ValueError:
            print(f"<Transacoes>: Data inválida '{data}'. Use o formato YYYY-MM-DD.")
            return False
            
    atributos_transacao ={
        "id": despesa["transacao"],
        "data": data,
        "operador": operador,
        "descricao": descricao,
        "valor": valor
    }
    
    # Verifica os campos que possui entrada e criar uma lista
    campos_atualizar_despesa = [campo for campo , entrada in atributos_despesa.items() if entrada is not None]
    params_despesa = [atributos_despesa[campo] for campo in campos_atualizar_despesa]
    params_despesa.append(id)
    campos_atualizar_despesa_query = [f"{campo} = ?" for campo in  campos_atualizar_despesa]
    
    query_despesa = f"""
        UPDATE Despesas
        SET {" , ".join(campos_atualizar_despesa_query)}
        WHERE id = ?
    """
    
    if campos_atualizar_despesa:
        try:
            # atualizando atributos de despesa
            with closing(_conectar()) as conn:
                cursor = conn.cursor()
                cursor.execute(query_despesa, params_despesa)
                conn.commit()
        except sqlite3.Error as erro:
            print(f"<Despesas>: Erro ao atualizar despesa ID {id}: {erro}")
            return False

    # atualizando atributes de transação
    transacao_atualizada = editar_transacao(**atributos_transacao)
    if not transacao_atualizada:
        return False

    return True

def listar_despesas(
    # Parâmetros da tabela 'Transacoes'
    operador: str | list[str] | tuple[str, ...] | None = None,
    descricao: str | None = None,
    data: date | str | None = None,    
    valor: float | None = None, 
    # Parâmetros compostos
    data_inicial: date | str | None = None,
    data_final: date | str | None = None,
    valor_minimo: float | None = None,
    valor_maximo: float | None = None,

    # Parâmetro da tabela 'Despesas'
    forma_pagamento: int | list[int] | tuple[int, ...] | None = None,
    tipo: str | None = None,
    total_parcelas: int | None = None,
    parcelas_pagas: int | None = None,
    quitado: bool | None = None,
    relevancia: str | None = None,
    classificacao : str | None = None,    
)-> list[dict]:
    """
    Descrição:
        Esta função retorna despesa com base nos parâmetros inseridos ou todos os registros se nenhum parâmetro for 
        adicionado. 

    Retorno:
        Lista de dicionários

    Observações:
        Filtros exatos (data, valor) têm precedência sobre intervalos.

    Dependências:
        *_conectar()
    """

    #Verificações

    # verifca operador e faz o devido tratamento e encerra a função caso necessário
    operador_resultado = _tratar_filtro_operador(operador, "Despesas")

    if operador_resultado is not None:
        valido, pessoa_id = operador_resultado # os ids estão armazenados na pessoa_id
        if not valido:
            return []
    else:
        pessoa_id = None
    
   

    
