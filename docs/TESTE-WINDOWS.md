# Teste no Windows: gamma-launcher com download pelo navegador

Este fork do gamma-launcher instala o S.T.A.L.K.E.R. Anomaly + G.A.M.M.A. e contorna o
bloqueio do ModDB para IPs do Brasil: quando o ModDB recusa o download direto (Cloudflare),
os links abrem no navegador, você resolve a verificação uma vez e os downloads seguem sozinhos,
vários ao mesmo tempo.

No Linux isso já foi testado. **No Windows ainda não**: é o que precisamos que você teste.

## O que precisa

- Windows 10 ou 11, 64 bits
- **~150 GB livres** (Anomaly ~17 GB, G.A.M.M.A. ~85 GB, cache dos downloads ~50 GB) e ~12 GB livres no disco do `%TEMP%`
- **7-Zip** instalado no caminho padrão: <https://www.7-zip.org/>
- **UnRAR.dll** (biblioteca para abrir .rar): baixe o "UnRAR.dll" em <https://www.rarlab.com/rar_add.htm>
  e instale no caminho padrão (`C:\Program Files (x86)\UnrarDLL`)
- Um navegador da família Chromium: **Edge** (já vem no Windows), Chrome, Brave ou Vivaldi
- Opcional: **Git** (<https://git-scm.com/>); sem ele os repositórios do GAMMA são baixados como zip

## Passo a passo

1. Baixe o `gamma-launcher.exe` da página de releases do fork:
   <https://github.com/deadlynch/gamma-launcher/releases>
   O Windows pode avisar que o arquivo não é reconhecido (não é assinado): "Mais informações" → "Executar assim mesmo".

2. Crie uma pasta **com caminho curto** (o GAMMA tem caminhos longos e o Windows limita a 260 caracteres),
   por exemplo `C:\G`, e coloque o `gamma-launcher.exe` nela.

3. Abra o **PowerShell** nessa pasta (Shift + clique direito na pasta → "Abrir janela do PowerShell aqui")
   e rode:

   ```powershell
   .\gamma-launcher.exe full-install --anomaly C:\G\Anomaly --gamma C:\G\GAMMA --cache-directory C:\G\cache --keep-going 2>&1 | Tee-Object -FilePath C:\G\install.log
   ```

4. Quando aparecer a mensagem *"ModDB is asking for a browser check"*, uma janela do navegador abre
   (com um perfil separado, não mexe no seu navegador normal):
   - se aparecer a verificação do Cloudflare ("Verifique se você é humano"), resolva;
   - **não feche essa janela** até a instalação terminar; ela é reiniciada sozinha a cada ~60 abas;
   - se um download ficar parado pedindo "Manter"/"Keep", clique em manter.
     Para não ter esses avisos, rode de novo com `--browser-no-warnings` no fim do comando.

5. A instalação é longa (horas). Se parar ou der erro, **rode o mesmo comando de novo**: ele continua
   de onde parou e não baixa de novo o que já está no cache.

6. No fim, abra `C:\G\GAMMA\ModOrganizer.exe`. Se ele perguntar pela instância, escolha a instância
   portátil na própria pasta e informe o Anomaly em `C:\G\Anomaly`. Selecione o perfil **G.A.M.M.A**
   e rode o **Anomaly (DX11-AVX)**.

## O que reportar

Mande para quem te passou este teste:

- o arquivo `C:\G\install.log`;
- se o navegador abriu sozinho, qual navegador foi usado, e se precisou resolver a verificação;
- se os downloads rodaram em paralelo (aparece "already downloaded in the background" no log);
- se apareceu algum erro de 7z, UnRAR, caminho longo ou permissão;
- se o jogo chegou ao menu principal;
- prints de qualquer janela estranha (diálogo de "Salvar como", aviso de download, erro).

## Problemas conhecidos / dicas

| Sintoma | O que fazer |
|---|---|
| `7z default path not found` | Instale o 7-Zip no caminho padrão ou defina `$env:LAUNCHER_WIN32_7Z_PATH = "C:\caminho\do\7-Zip"` |
| `UnRARDLL is not installed` / `Couldn't find path to unrar library` | Instale o UnRAR.dll ou defina `$env:UNRAR_LIB_PATH = "C:\...\UnRAR64.dll"` |
| `You need at least ... GiB of space in TMPDIR` | Libere espaço no disco do `%TEMP%` ou rode antes `$env:TMP = "D:\tmp"; $env:TEMP = "D:\tmp"` |
| O navegador abre mas nada baixa por 5 minutos | Olhe a janela: verificação a resolver, download pedindo "Manter" ou download que falhou |
| Quer usar outro navegador | `--browser "C:\caminho\navegador.exe"` (sem `--user-data-dir` o download fica um por vez) |
| Quer forçar o navegador desde o início | `--moddb-mode browser` |
