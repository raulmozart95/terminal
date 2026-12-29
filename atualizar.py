"""Gera dados.json com juros, inflação, dólar, Focus e ações."""
import json, math
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ACOES = {"PETR4": "Petrobras", "VALE3": "Vale", "ITUB4": "Itaú", "BBAS3": "Banco do Brasil",
         "WEGE3": "WEG", "EMBJ3": "Embraer", "MGLU3": "Magazine Luiza"}
ARQ = Path(__file__).with_name("dados.json")
HOJE = datetime.now(ZoneInfo("America/Maceio"))


def serie_bcb(codigo):
    from bcb import sgs
    # limita a hoje: a Selic meta tem datas futuras na série
    df = sgs.get({"v": codigo}, start=(HOJE - timedelta(days=120)).strftime("%Y-%m-%d"),
                 end=HOJE.strftime("%Y-%m-%d")).dropna()
    return {"valor": float(df["v"].iloc[-1]), "data": df.index[-1].strftime("%d/%m")}


def focus():
    from bcb import Expectativas
    ep = Expectativas().get_endpoint("ExpectativasMercadoAnuais")
    saida = {}
    for nome in ("IPCA", "Selic", "Câmbio", "PIB Total"):
        df = (ep.query().filter(ep.Indicador == nome, ep.baseCalculo == 0,
                                ep.DataReferencia == str(HOJE.year + 1))
              .orderby(ep.Data.desc()).limit(1).collect())
        saida[nome] = float(df["Mediana"].iloc[0])
    return {"ano": HOJE.year + 1, "itens": saida}


def acoes():
    import yfinance as yf
    saida = []
    for cod, nome in ACOES.items():
        try:
            h = yf.Ticker(cod + ".SA").history(period="6mo", auto_adjust=False)["Close"].dropna()
            preco, ant = float(h.iloc[-1]), float(h.iloc[-2])
            if math.isnan(preco) or not ant:
                raise ValueError("sem preço")
            saida.append({"cod": cod, "nome": nome, "preco": preco, "var": (preco / ant - 1) * 100,
                          "data": h.index[-1].strftime("%d/%m")})
        except Exception as e:
            print(f"FALHA {cod}: {e}")
    return saida


def intraday():
    """Velas [data, abertura, máxima, mínima, fechamento, volume]. Não vai para o git."""
    import yfinance as yf
    janelas = {"2m": "1d", "5m": "2d", "15m": "5d", "30m": "10d", "60m": "1mo", "1d": "5y"}
    saida = {}
    for cod in ACOES:
        saida[cod] = {}
        for intervalo, periodo in janelas.items():
            try:
                h = yf.Ticker(cod + ".SA").history(period=periodo, interval=intervalo, auto_adjust=False)
                h = h[["Open", "High", "Low", "Close", "Volume"]].dropna()
                if intervalo == "1d":
                    fmt = "%d/%m/%y"
                else:
                    fmt, h.index = "%d/%m %H:%M", h.index.tz_convert("America/Maceio")
                saida[cod][intervalo] = [[t.strftime(fmt)] + [round(float(x), 2) for x in r[:4]] + [int(r[4])]
                                         for t, r in zip(h.index, h.values)]
            except Exception as e:
                print(f"FALHA {cod} {intervalo}: {e}")
    ARQ.with_name("intraday.json").write_text(json.dumps(saida, separators=(",", ":")), encoding="utf-8")


def main():
    antigo = json.loads(ARQ.read_text(encoding="utf-8")) if ARQ.exists() else {}
    novo, falhas = dict(antigo), []
    fontes = {"selic": lambda: serie_bcb(432), "ipca12": lambda: serie_bcb(13522),
              "dolar": lambda: serie_bcb(1), "focus": focus}
    for chave, fn in fontes.items():
        try:
            novo[chave] = fn()
        except Exception as e:
            falhas.append(chave)
            print(f"FALHA {chave}: {e}")
    por_cod = {a["cod"]: a for a in antigo.get("acoes", [])}
    try:
        frescas = {a["cod"]: a for a in acoes()}
    except Exception as e:
        frescas = {}
        print(f"FALHA acoes: {e}")
    if len(frescas) < len(ACOES):
        falhas.append("acoes")
    por_cod.update(frescas)
    novo["acoes"] = [por_cod[c] for c in ACOES if c in por_cod]
    novo["falhas"] = falhas
    novo["gerado"] = HOJE.strftime("%d/%m %H:%M")
    ARQ.write_text(json.dumps(novo, ensure_ascii=False), encoding="utf-8")
    intraday()


if __name__ == "__main__":
    main()
