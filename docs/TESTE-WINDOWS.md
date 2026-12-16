# Instalar o S.T.A.L.K.E.R. G.A.M.M.A. no Windows

Este fork do gamma-launcher instala o Anomaly + G.A.M.M.A. e contorna o bloqueio do ModDB para
IPs do Brasil: quando o ModDB recusa o download automático, os links abrem no navegador e os
downloads seguem sozinhos.

## Como instalar

1. Baixe o **`gamma-launcher.exe`** da página de releases:
   <https://github.com/deadlynch/gamma-launcher/releases>
   (o Windows pode avisar que o arquivo não é reconhecido: "Mais informações" → "Executar assim mesmo").
2. Dê **dois cliques** no `gamma-launcher.exe`. Abre um menu:

   ```
   ================================================================
     Instalador do S.T.A.L.K.E.R. G.A.M.M.A.
   ================================================================
     Pasta: C:\GAMMA  (480 GB livres)
     Status: ainda não instalado

     1) Instalar o G.A.M.M.A.
     2) Trocar a pasta de instalação
     0) Sair
   ```

3. Tecle **1** e Enter. O instalador confere o espaço em disco e o 7-Zip (se faltar, ele abre a
   página para você instalar) e começa. Leva algumas horas; pode deixar rodando.
4. Se uma janela do navegador abrir sozinha: resolva a verificação "sou humano", se aparecer,
   e **não feche essa janela** até o fim.
5. Se parar ou der erro, abra de novo e escolha a mesma opção: continua de onde parou.

Depois de instalado, o mesmo menu serve para **Jogar**, **Atualizar o G.A.M.M.A.**, limpar o cache
de shaders e abrir a pasta do jogo.

## O que precisa

- Windows 10 ou 11, 64 bits
- **~150 GB livres** e ~12 GB livres no disco do `%TEMP%`
- **7-Zip** (o instalador avisa e abre a página se faltar)
- Um navegador da família Chromium: **Edge** (já vem no Windows), Chrome, Brave ou Vivaldi

## Se der problema

Tudo o que aparece na tela também vai para o arquivo **`C:\GAMMA\gamma-launcher.log`**
(ou `gamma-launcher.log` dentro da pasta que você escolheu). Mande esse arquivo para quem te
passou o instalador, junto com prints de qualquer janela estranha.

## Para quem prefere a linha de comando

Todos os comandos continuam funcionando; `gamma-launcher.exe --help` lista as opções. O menu faz o
equivalente a:

```powershell
.\gamma-launcher.exe full-install --anomaly C:\GAMMA\Anomaly --gamma C:\GAMMA\GAMMA --cache-directory C:\GAMMA\cache --keep-going --browser-no-warnings
```
