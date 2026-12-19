# Regnum Chat Translator

[Español](../README.md) · [English](README.en.md) · [Deutsch](README.de.md) · **Português** · [繁體中文](README.zh-TW.md)

Lê o painel de chat de Champions of Regnum do ecrã, passa-lhe OCR e traduz
numa janela pequena que fica sempre à frente. Também traduz o que quer dizer
e deixa-o na área de transferência.

Apenas leitura do ecrã — sem acesso à memória, sem pacotes, sem ficheiros do
jogo.

![O tradutor ao lado do jogo](app-window.png)

Para configurar marcam-se dois retângulos sobre o jogo: verde para o texto do
chat, amarelo para a barra de separadores.

![Selecionar a área de chat e a barra de separadores](area-selection.png)

---

### Plataformas

| | Captura | Estado |
|---|---|---|
| Linux / XWayland (GNOME, KDE Wayland) | `x11window` | verificado |
| Linux / X11 | `mss` ou `x11window` | funciona |
| Windows | `mss` | **não verificado em hardware real** |
| Linux / janela Wayland nativa | nenhuma | não suportado |

No Wayland, o `mss` devolve uma imagem preta e o D-Bus do GNOME responde
`AccessDenied`, por isso lê-se diretamente a janela XWayland.

Em repouso gasta cerca de 1 % de um núcleo, descendo a 0,3 % com o chat
parado. O OCR só corre quando o painel mudou.

---

### O que faz

O painel de chat do jogo é lido do ecrã por OCR e traduzido para o idioma
escolhido, numa janela que fica sempre à frente. No separador **Escrever**
traduz-se o que quer dizer e fica na área de transferência.

Nomes de quem fala, objetos entre parênteses retos e os nomes próprios do jogo
(Alsius, Syrtis, Ignis, fortes e castelos) não são traduzidos — um nome de
objeto traduzido não corresponde a nada no mercado.

### Requisitos

- Python 3.10 ou superior
- Tesseract OCR com os pacotes de idioma necessários
- Linux com X11 ou XWayland, ou Windows

```bash
# Debian / Ubuntu
sudo apt install tesseract-ocr tesseract-ocr-por tesseract-ocr-eng
```

### Instalação

```bash
git clone https://github.com/fatazity/regnum-translator.git
cd regnum-translator
python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
```

No Windows: `py -m venv venv` e depois
`venv\Scripts\python -m pip install -r requirements.txt`.

### Utilização

Com o jogo aberto:

```bash
./run.sh            # Linux / macOS
run.bat             # Windows
```

Na primeira vez marque dois retângulos em **Reselecionar áreas**:

1. **Verde — o texto do chat.** Sem a barra de separadores acima nem a linha de
   entrada abaixo. Carregue na tecla de chat (T) antes, para a ver.
2. **Amarelo — a barra de separadores**, com as margens superior e inferior. A
   margem inferior identifica o separador ativo.

A barra de estado mostra depois a correlação; acima de 0,85 está bem.

### Motores

Tentados por ordem; os que não estiverem configurados são saltados. Cada um tem
um botão **testar** que envia uma frase e mostra a resposta.

| Motor | Chave | Limite |
|---|---|---|
| `google_free` | não | não documentado, limita por IP |
| `deepl` | sim | plano gratuito mensal |
| `google_cloud` | sim | primeiros 500 000 caracteres por mês |
| `libretranslate` | a sua instância | o que alojar |
| `mymemory` | não | 5000 caracteres/dia, 50000 com email |

### Limites

- A tradução **não volta para o jogo** — não há API. O seu texto vai para a
  área de transferência e cola-o à mão.
- O OCR não é perfeito, sobretudo com letra pequena.
- Se arrastar outra janela do jogo por cima do chat, a leitura pausa sozinha.

### Resolução de problemas

- **«painel de chat não visível»** — algo o tapa; a leitura recomeça sozinha.
  Se nada estiver por cima e persistir, reselecione as áreas.
- **Linhas sem sentido** — o retângulo verde inclui a barra de separadores ou a
  linha de entrada. Carregue na tecla de chat (T) e marque de novo.
- **«Google limitado»** — o ponto de acesso gratuito limita por IP. A cadeia passa
  ao seguinte e tenta de novo; se for constante, acrescente uma chave de API.
- **Acentos mal lidos** — instale o pacote Tesseract desse idioma e escolha-o em
  OCR (`por+eng` em vez de `eng`).

---

## Créditos

Ideia da comunidade OverWulf: **Qanar** fez o primeiro tradutor (2024) e **Ben**
acrescentou o OCR (2025). Esta é uma implementação independente.
