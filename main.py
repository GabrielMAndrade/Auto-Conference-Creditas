import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit, parse_qs

from dotenv import dotenv_values
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException,
    StaleElementReferenceException,
    ElementClickInterceptedException,
    ElementNotInteractableException,
    WebDriverException,
)


def main():
    pasta = Path(__file__).resolve().parent
    config = {**os.environ, **dotenv_values(pasta / '.env')}
    LOGIN = config.get('CREDITAS_LOGIN') or ''
    SENHA = config.get('CREDITAS_SENHA') or ''
    CPF = re.sub(r'\D', '', config.get('CPF_CLIENTE') or '')
    HEADLESS = (config.get('HEADLESS') or 'false').strip().lower() == 'true'
    ESPERA_APOS_PESQUISA = 5
    ESTABILIDADE_CARD = 1
    URL_LOGIN = 'https://parceiros.creditas.com.br/auth/login/'
    URL_BASE = 'https://parceiros.creditas.com.br/'

    # XPaths fornecidos para o portal Creditas.
    FORM = '/html/body/main/div/div/main/div[2]/div[1]/div/form'
    USUARIO = FORM + '/div[1]/div/input'
    PASSWORD = FORM + '/div[2]/div/input'
    ENTRAR = FORM + '/div[3]/div[1]/button'
    LISTA = '/html/body/main/div[2]/section/main/div[4]/div[2]/div'
    PRIMEIRO_CARD = LISTA + '/div[1]/div'
    VALOR_LIBERADO = LISTA + '/div[2]/div/div[1]/div/button'
    PARCELAS = LISTA + '/div[1]/div[2]/div/div[1]/div/div/div[3]/span'
    STATUS = LISTA + '/div[1]/div[1]/div/td[4]/div/div/p'

    destino = pasta / 'resultados' / 'resultado_creditas.json'
    driver = None
    etapa = 'Configurar consulta'

    def salvar(resultado):
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario = destino.with_suffix('.json.tmp')
        temporario.write_text(
            json.dumps(resultado, ensure_ascii=False, indent=4),
            encoding='utf-8',
        )
        temporario.replace(destino)

    def registrar_etapa(nome):
        nonlocal etapa
        etapa = nome
        print(nome, flush=True)

    def separar_parcelas(texto):
        # Preserva o texto bruto, mesmo se o formato do portal variar.
        qtd = re.search(r'(?<![\d,.])(\d{1,3})\s*(?:[xX×]|parcelas?\b|vezes\b)', texto, re.I)
        valor = re.search(r'R\$\s*(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}', texto, re.I)
        return (int(qtd.group(1)) if qtd else None,
                valor.group(0) if valor else None)

    try:
        # Não deixa o resultado anterior disponível como se fosse desta consulta.
        salvar({'sucesso': False, 'banco': 'Creditas', 'cpf_consultado': CPF,
                'status': 'processando'})
        if not LOGIN or not SENHA or len(CPF) != 11:
            raise ValueError('Configure CREDITAS_LOGIN, CREDITAS_SENHA e CPF_CLIENTE no .env.')

        options = webdriver.ChromeOptions()
        options.add_argument('--disable-notifications')
        if HEADLESS:
            options.add_argument('--headless=new')
            options.add_argument('--window-size=1920,1080')
        else:
            options.add_argument('--start-maximized')

        registrar_etapa(f'Abrir Chrome | Headless: {HEADLESS}')
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(60)

        def espera(segundos=60):
            return WebDriverWait(driver, segundos, poll_frequency=0.2,
                ignored_exceptions=(StaleElementReferenceException,
                                    ElementClickInterceptedException,
                                    ElementNotInteractableException))

        def clicar(xpath):
            def tentativa(d):
                el = EC.element_to_be_clickable((By.XPATH, xpath))(d)
                if not el:
                    return False
                el.click()
                return True
            espera().until(tentativa)

        def preencher(xpath, valor):
            el = espera().until(EC.element_to_be_clickable((By.XPATH, xpath)))
            el.click()
            el.send_keys(Keys.CONTROL, 'a')
            el.send_keys(Keys.BACKSPACE)
            el.send_keys(valor)

        def texto(xpath):
            for el in driver.find_elements(By.XPATH, xpath):
                if el.is_displayed():
                    valor = el.text.strip()
                    if valor:
                        return valor
            return False

        def pagina_carregada(d):
            return d.execute_script('return document.readyState') == 'complete'

        def autenticado(d):
            endereco = urlsplit(d.current_url)
            return (endereco.hostname == 'parceiros.creditas.com.br'
                    and endereco.path in ('', '/')
                    and pagina_carregada(d)
                    and not any(el.is_displayed() for el in d.find_elements(By.XPATH, USUARIO)))

        registrar_etapa('Acessar portal Creditas')
        driver.get(URL_LOGIN)
        registrar_etapa('Preencher login e senha')
        preencher(USUARIO, LOGIN)
        preencher(PASSWORD, SENHA)
        clicar(ENTRAR)

        registrar_etapa('Aguardar autenticação e carregamento da página inicial')
        espera(120).until(autenticado)
        espera().until(EC.visibility_of_element_located((By.XPATH, '/html/body/main/div[2]/section/main')))

        registrar_etapa('Pesquisar CPF pela URL')
        cpf_formatado = f'{CPF[:3]}.{CPF[3:6]}.{CPF[6:9]}-{CPF[9:]}'
        url_pesquisa = URL_BASE + '?' + urlencode({'productType': 'AUTO_REFI', 'query': cpf_formatado})
        # Uma nova navegação evita reutilizar diretamente a lista anterior.
        driver.get(url_pesquisa)

        def pesquisa_carregada(d):
            url = urlsplit(d.current_url)
            params = parse_qs(url.query)
            query = re.sub(r'\D', '', params.get('query', [''])[0])
            return (url.hostname == 'parceiros.creditas.com.br'
                    and url.path in ('', '/')
                    and query == CPF
                    and params.get('productType', [''])[0] == 'AUTO_REFI'
                    and pagina_carregada(d))

        espera().until(pesquisa_carregada)
        time.sleep(ESPERA_APOS_PESQUISA)

        registrar_etapa('Aguardar primeiro card atualizado')
        ultima_assinatura = None
        desde = 0.0

        def card_estavel(d):
            nonlocal ultima_assinatura, desde
            if not pesquisa_carregada(d):
                ultima_assinatura = None
                return False
            el = EC.element_to_be_clickable((By.XPATH, PRIMEIRO_CARD))(d)
            if not el or not el.text.strip():
                ultima_assinatura = None
                return False
            assinatura = (el.id, el.text.strip())
            agora = time.monotonic()
            if assinatura != ultima_assinatura:
                ultima_assinatura = assinatura
                desde = agora
                return False
            return el if agora - desde >= ESTABILIDADE_CARD else False

        espera().until(card_estavel)

        registrar_etapa('Abrir primeira proposta')
        clicar(PRIMEIRO_CARD)

        registrar_etapa('Capturar valor liberado')
        valor_liberado = espera().until(lambda d: texto(VALOR_LIBERADO))
        registrar_etapa('Capturar quantidade e valor das parcelas')
        parcelas = espera().until(lambda d: texto(PARCELAS))
        registrar_etapa('Capturar estado da proposta')
        status = espera().until(lambda d: texto(STATUS))
        qtd, valor_parcela = separar_parcelas(parcelas)

        registrar_etapa('Salvar resultado')
        salvar({
            'sucesso': True,
            'banco': 'Creditas',
            'cpf_consultado': CPF,
            'valor_liberado_ao_cliente': valor_liberado,
            'quantidade_e_valor_parcelas': parcelas,
            'qtd_parcelas': qtd,
            'valor_parcela': valor_parcela,
            'status_proposta': status,
        })
        print(f'Consulta concluída. Resultado salvo em: {destino}', flush=True)
        return 0

    except Exception as erro:
        if isinstance(erro, TimeoutException):
            mensagem = f'Tempo limite excedido na etapa: {etapa}. Verifique o portal e o XPath correspondente.'
        elif isinstance(erro, ValueError):
            mensagem = str(erro)
        else:
            # Evita vazar credenciais ou dados de páginas no log.
            mensagem = f'Falha na etapa {etapa}: {type(erro).__name__}'
        print(mensagem, flush=True)
        salvar({'sucesso': False, 'banco': 'Creditas', 'cpf_consultado': CPF,
                'etapa': etapa, 'erro': mensagem})
        return 1
    finally:
        if driver is not None:
            try:
                driver.quit()
            except WebDriverException:
                pass


if __name__ == '__main__':
    raise SystemExit(main())
