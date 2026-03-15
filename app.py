import customtkinter as ctk
import sounddevice as sd
import soundfile as sf
import yt_dlp
import threading
import os
import sys
import numpy as np
import json
import requests
from datetime import datetime
from PIL import Image # <-- Nova biblioteca para carregar a sua logo!

# --- Configuração do Sistema de Arquivos ---
pasta_script = os.path.dirname(os.path.abspath(__file__))
pasta_musicas = os.path.join(pasta_script, "Musicas")

if not os.path.exists(pasta_musicas):
    os.makedirs(pasta_musicas)

arquivo_presets = os.path.join(pasta_musicas, "presets.json")
arquivo_noticias = os.path.join(pasta_musicas, "news.json")

# --- Paleta de Cores Estética Y2K / Nu-Metal ---
BG_COLOR = "#050505"       
FRAME_COLOR = "#121212"    
RED_ACCENT = "#8c0000"     
RED_HOVER = "#cc0000"      
TEXT_MAIN = "#ffffff"      
TEXT_MUTED = "#666666"     

# --- Variáveis Globais de Controle ---
arquivo_atual = None
arquivo_carregado = None
stream_musica = None
stream_metronomo = None
dados_audio = None
track_metronomo = None
taxa_amostragem = 0
posicao_atual = 0
posicao_metronomo = 0
tocando = False
volume_atual = 1.0 
volume_metronomo = 1.0 

# ==========================================
# SISTEMA DE NOTÍCIAS (COMM LINK)
# ==========================================
def obter_mensagens_servidor():
    # Tentar buscar de URL remota primeiro
    url_remota = "https://raw.githubusercontent.com/seu-usuario/seu-repo/main/news.json"  # Substitua pela sua URL
    try:
        response = requests.get(url_remota, timeout=5)
        if response.status_code == 200:
            return response.json()
    except Exception:
        pass  # Fallback para local
    
    # Fallback local
    if os.path.exists(arquivo_noticias):
        try:
            with open(arquivo_noticias, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    # Fallback para mensagens padrão
    return [
        {
            "data": "14/MAR/2026", 
            "tag": "[ SYSTEM ]", 
            "titulo": "SILENT BREAKERS ATIVADO",
            "texto": "Bem-vindo ao estúdio underground. Verifique as transmissões para desafios e novidades."
        }
    ]

def salvar_noticias(noticias):
    with open(arquivo_noticias, 'w', encoding='utf-8') as f:
        json.dump(noticias, f, indent=4, ensure_ascii=False)

def atualizar_noticias():
    # Removido: busca externa. Agora é manual.
    return obter_mensagens_servidor()

def atualizar_interface_mensagens():
    global mensagens
    mensagens = atualizar_noticias()
    # Limpar e recriar os posts
    for widget in frame_posts.winfo_children():
        widget.destroy()
    for msg in mensagens:
        card_msg = ctk.CTkFrame(frame_posts, fg_color=FRAME_COLOR, corner_radius=0, border_width=1, border_color="#333333")
        card_msg.pack(pady=10, padx=10, fill="x")
        header_post = ctk.CTkFrame(card_msg, fg_color="transparent")
        header_post.pack(fill="x", padx=15, pady=(15, 5))
        ctk.CTkLabel(header_post, text=msg["data"], font=("Courier New", 12, "bold"), text_color=TEXT_MUTED).pack(side="left")
        ctk.CTkLabel(header_post, text=msg["tag"], font=("Courier New", 12, "bold"), text_color=RED_ACCENT).pack(side="right")
        ctk.CTkLabel(card_msg, text=msg["titulo"], font=("Impact", 18), text_color=TEXT_MAIN, anchor="w").pack(fill="x", padx=15, pady=0)
        ctk.CTkLabel(card_msg, text=msg["texto"], font=("Courier New", 13), text_color="#a0a0a0", anchor="w", justify="left", wraplength=600).pack(fill="x", padx=15, pady=(5, 15))

mensagens = obter_mensagens_servidor()

# ==========================================
# GERENCIADOR DE PRESETS E BIBLIOTECA
# ==========================================
def ler_presets():
    if os.path.exists(arquivo_presets):
        try:
            with open(arquivo_presets, 'r', encoding='utf-8') as f: return json.load(f)
        except Exception: return {}
    return {}

def salvar_preset():
    if not arquivo_atual:
        lbl_status_player.configure(text="⚠️ CARREGUE UMA MÚSICA PRIMEIRO", text_color="orange")
        return
    try: bpm_val = float(entry_bpm.get())
    except ValueError:
        lbl_status_player.configure(text="⚠️ DIGITE UM BPM VÁLIDO", text_color="orange")
        return

    nome_arquivo = os.path.basename(arquivo_atual)
    presets = ler_presets()
    presets[nome_arquivo] = {"bpm": bpm_val}
    with open(arquivo_presets, 'w', encoding='utf-8') as f: json.dump(presets, f, indent=4)
        
    lbl_status_player.configure(text=f"BPM {bpm_val} SALVO", text_color=RED_HOVER)
    atualizar_lista_biblioteca()

def carregar_da_biblioteca(nome_arquivo, bpm_salvo, titulo):
    global arquivo_atual
    arquivo_atual = os.path.join(pasta_musicas, nome_arquivo)
    tabview.set("PLAYER")
    lbl_nome_musica.configure(text=titulo.upper())
    botao_play.configure(state="normal", fg_color=RED_ACCENT)
    lbl_status_player.configure(text="MÚSICA CARREGADA", text_color=TEXT_MUTED)
    entry_bpm.delete(0, 'end')
    if bpm_salvo != "N/A":
        entry_bpm.insert(0, str(bpm_salvo))
        switch_metronomo.select() 
    else: switch_metronomo.deselect()
    parar_audio() 

def atualizar_lista_biblioteca():
    for widget in frame_lista_bib.winfo_children(): widget.destroy()
    presets = ler_presets()
    arquivos_wav = [f for f in os.listdir(pasta_musicas) if f.endswith('.wav')]
    
    # Atualiza o contador na tela HOME
    lbl_status_arquivos.configure(text=f"{len(arquivos_wav)} TRACKS OFFLINE")
    
    if not arquivos_wav:
        ctk.CTkLabel(frame_lista_bib, text="BIBLIOTECA VAZIA", text_color=TEXT_MUTED, font=("Arial Black", 14)).pack(pady=30)
        return
        
    for arq in arquivos_wav:
        card = ctk.CTkFrame(frame_lista_bib, fg_color=FRAME_COLOR, corner_radius=0, border_width=1, border_color="#333333")
        card.pack(pady=5, padx=10, fill="x")
        bpm_salvo = presets.get(arq, {}).get("bpm", "N/A")
        texto_bpm = f" | BPM: {bpm_salvo}" if bpm_salvo != "N/A" else ""
        nome_exibicao = os.path.splitext(arq)[0].upper()
        
        lbl_titulo = ctk.CTkLabel(card, text=f"{nome_exibicao}{texto_bpm}", font=("Impact", 16), text_color=TEXT_MAIN, anchor="w")
        lbl_titulo.pack(side="left", padx=15, pady=15, fill="x", expand=True)
        btn_carregar = ctk.CTkButton(card, text="CARREGAR", width=80, fg_color=RED_ACCENT, hover_color=RED_HOVER, corner_radius=0, font=("Arial Black", 12),
                                   command=lambda a=arq, b=bpm_salvo, n=nome_exibicao: carregar_da_biblioteca(a, b, n))
        btn_carregar.pack(side="right", padx=15, pady=15)

# ==========================================
# MOTOR DE BUSCA E DOWNLOAD
# ==========================================
def buscar_no_youtube():
    musica = entry_busca.get()
    instrumento = menu_busca_inst.get()
    if not musica: return
    for widget in frame_lista.winfo_children(): widget.destroy()
    label_status.configure(text="BUSCANDO SINAIS...", text_color=TEXT_MUTED)
    botao_buscar.configure(state="disabled")
    termo_busca = f"{musica} backing track no {instrumento.lower()}" if instrumento != "Vocal" else f"{musica} official instrumental"

    def thread_busca():
        try:
            with yt_dlp.YoutubeDL({'quiet': True}) as ydl:
                info = ydl.extract_info(f"ytsearch5:{termo_busca}", download=False)
                resultados = info.get('entries', [])
            app.after(0, mostrar_resultados, resultados)
        except Exception:
            app.after(0, lambda: label_status.configure(text="ERRO NA BUSCA", text_color=RED_HOVER))
    threading.Thread(target=thread_busca).start()

def mostrar_resultados(resultados):
    label_status.configure(text="SELECIONE A FAIXA", text_color=TEXT_MAIN)
    botao_buscar.configure(state="normal")
    if not resultados: return

    for res in resultados:
        titulo = res.get('title', 'Sem Título').upper()
        url_video = res.get('original_url') or res.get('url')
        card = ctk.CTkFrame(frame_lista, fg_color=FRAME_COLOR, corner_radius=0, border_width=1, border_color="#333333")
        card.pack(pady=5, padx=10, fill="x")
        ctk.CTkLabel(card, text=titulo, font=("Impact", 14), text_color=TEXT_MAIN, anchor="w").pack(side="left", padx=10, pady=15, fill="x", expand=True)
        btn_baixar = ctk.CTkButton(card, text="DOWNLOAD", width=80, fg_color="#333333", hover_color=RED_ACCENT, corner_radius=0, font=("Arial Black", 10),
                                   command=lambda u=url_video, t=titulo: iniciar_download(u, t))
        btn_baixar.pack(side="right", padx=10, pady=15)

def iniciar_download(url, titulo):
    label_status.configure(text=f"EXTRAINDO ÁUDIO: {titulo[:20]}...", text_color=RED_HOVER)
    def thread_download():
        global arquivo_atual
        opcoes_download = {
            'format': 'bestaudio/best',
            'outtmpl': os.path.join(pasta_musicas, '%(title)s.%(ext)s'),
            'quiet': True,
            'postprocessors': [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'wav'}],
        }
        try:
            with yt_dlp.YoutubeDL(opcoes_download) as ydl:
                info = ydl.extract_info(url, download=True)
                arquivo_atual = os.path.splitext(ydl.prepare_filename(info))[0] + '.wav'
            app.after(0, lambda: label_status.configure(text="DOWNLOAD COMPLETO", text_color=TEXT_MAIN))
            app.after(0, atualizar_lista_biblioteca) 
        except Exception:
            app.after(0, lambda: label_status.configure(text="ERRO NO DOWNLOAD", text_color=RED_HOVER))
    threading.Thread(target=thread_download).start()

# ==========================================
# MOTOR DO PLAYER E ROTAS
# ==========================================
def gerar_percussao(taxa, freq=1000, duracao=0.05):
    t = np.linspace(0, duracao, int(taxa * duracao), False)
    envelope = np.exp(-t * 60) 
    onda = np.sin(2 * np.pi * freq * t) * envelope
    return np.column_stack((onda, onda)).astype('float32')

def preparar_track_metronomo(bpm_val, tamanho_total, taxa):
    track = np.zeros((tamanho_total, 2), dtype='float32')
    frames_batida = int(taxa * (60.0 / bpm_val))
    beep_forte = gerar_percussao(taxa, 1200, 0.05)
    beep_fraco = gerar_percussao(taxa, 800, 0.05)
    
    batida_atual = 0
    for i in range(0, tamanho_total, frames_batida):
        beep = beep_forte if batida_atual % 4 == 0 else beep_fraco
        fim = min(i + len(beep), tamanho_total)
        track[i:fim] = beep[:fim-i]
        batida_atual += 1
    return track

def obter_dispositivos_saida():
    try: return list(dict.fromkeys([dev['name'] for dev in sd.query_devices() if dev['max_output_channels'] > 0]))
    except: return ["Nenhum"]

def formatar_tempo(segundos):
    m, s = divmod(int(segundos), 60)
    return f"{m}:{s:02d}"

def callback_musica(outdata, frames, time, status):
    global posicao_atual, tocando, volume_atual
    if not tocando:
        outdata.fill(0)
        raise sd.CallbackStop()
    chunk = frames
    if posicao_atual + chunk > len(dados_audio): chunk = len(dados_audio) - posicao_atual
    outdata[:chunk] = dados_audio[posicao_atual:posicao_atual + chunk] * volume_atual
    if chunk < frames:
        outdata[chunk:] = 0
        tocando = False
        raise sd.CallbackStop()
    posicao_atual += chunk

def callback_metronomo(outdata, frames, time, status):
    global posicao_metronomo, tocando, volume_metronomo
    if not tocando or track_metronomo is None:
        outdata.fill(0)
        raise sd.CallbackStop()
    chunk = frames
    if posicao_metronomo + chunk > len(track_metronomo): chunk = len(track_metronomo) - posicao_metronomo
    outdata[:chunk] = track_metronomo[posicao_metronomo:posicao_metronomo + chunk] * volume_metronomo
    if chunk < frames: outdata[chunk:] = 0
    posicao_metronomo += chunk

def atualizar_interface_tempo():
    if tocando and dados_audio is not None:
        segundos_atuais = posicao_atual / taxa_amostragem
        lbl_tempo_atual.configure(text=formatar_tempo(segundos_atuais))
        slider_progresso.set((posicao_atual / len(dados_audio)) * 100)
        app.after(100, atualizar_interface_tempo)
    elif not tocando and (dados_audio is not None and posicao_atual >= len(dados_audio)):
        parar_audio()

def alterar_progresso(valor):
    global posicao_atual, posicao_metronomo
    if dados_audio is not None:
        novo_frame = int((float(valor) / 100.0) * len(dados_audio))
        posicao_atual = novo_frame
        posicao_metronomo = novo_frame 
        lbl_tempo_atual.configure(text=formatar_tempo(novo_frame / taxa_amostragem))

def atualizar_volume(valor): global volume_atual; volume_atual = float(valor) / 100.0
def atualizar_volume_metronomo(valor): global volume_metronomo; volume_metronomo = float(valor) / 100.0

def tocar_audio():
    global stream_musica, stream_metronomo, dados_audio, track_metronomo, taxa_amostragem, posicao_atual, posicao_metronomo, tocando, arquivo_carregado
    if not arquivo_atual or not os.path.exists(arquivo_atual): return

    id_musica, id_metro = None, None
    for i, dev in enumerate(sd.query_devices()):
        if dev['name'] == menu_musica.get() and dev['max_output_channels'] > 0: id_musica = i
        if dev['name'] == menu_metronomo.get() and dev['max_output_channels'] > 0: id_metro = i
    if id_musica is None: return

    if dados_audio is None or arquivo_carregado != arquivo_atual:
        dados_audio, taxa_amostragem = sf.read(arquivo_atual, dtype='float32')
        arquivo_carregado = arquivo_atual
        if len(dados_audio.shape) == 1: dados_audio = np.column_stack((dados_audio, dados_audio))
        lbl_tempo_total.configure(text=formatar_tempo(len(dados_audio) / taxa_amostragem))

    usar_metro = switch_metronomo.get() == 1
    bpm_string = entry_bpm.get()

    def rotina_play(usar_metronomo, bpm_str):
        global tocando, track_metronomo, stream_musica, stream_metronomo
        lbl_status_player.configure(text="")
        
        if usar_metronomo:
            try: bpm = float(bpm_str)
            except ValueError:
                app.after(0, lambda: lbl_status_player.configure(text="⚠️ ERRO: BPM INVÁLIDO", text_color=RED_HOVER))
                return
                
            app.after(0, lambda: botao_play.configure(state="disabled", text="[ COUNTING ]"))
            track_metronomo = preparar_track_metronomo(bpm, len(dados_audio), taxa_amostragem)
            frames_batida = int(taxa_amostragem * (60.0 / bpm))
            count_in = np.zeros((frames_batida * 4, 2), dtype='float32')
            
            beep_f, beep_c = gerar_percussao(taxa_amostragem, 1200), gerar_percussao(taxa_amostragem, 800)
            for i in range(4):
                pos = i * frames_batida
                b = beep_f if i == 0 else beep_c
                count_in[pos:pos+len(b)] = b * volume_metronomo 
            if id_metro is not None:
                sd.play(count_in, samplerate=taxa_amostragem, device=id_metro)
                sd.wait()
        
        tocando = True
        app.after(0, lambda: botao_play.configure(state="disabled", text="[ PLAYING ]", text_color=BG_COLOR))
        
        stream_musica = sd.OutputStream(device=id_musica, samplerate=taxa_amostragem, channels=2, callback=callback_musica)
        stream_musica.start()
        
        if usar_metronomo and id_metro is not None:
            stream_metronomo = sd.OutputStream(device=id_metro, samplerate=taxa_amostragem, channels=2, callback=callback_metronomo)
            stream_metronomo.start()
            
        app.after(0, atualizar_interface_tempo)

    if stream_musica: stream_musica.stop()
    if stream_metronomo: stream_metronomo.stop()
    threading.Thread(target=rotina_play, args=(usar_metro, bpm_string)).start()

def parar_audio():
    global tocando, posicao_atual, posicao_metronomo
    tocando = False
    posicao_atual, posicao_metronomo = 0, 0
    if stream_musica: stream_musica.stop()
    if stream_metronomo: stream_metronomo.stop()
    botao_play.configure(state="normal", text="PLAY", text_color=TEXT_MAIN)
    slider_progresso.set(0)
    lbl_tempo_atual.configure(text="0:00")

def fechar_app():
    global tocando
    tocando = False
    if stream_musica: stream_musica.stop()
    if stream_metronomo: stream_metronomo.stop()
    app.quit()
    sys.exit(0)

# ==========================================
# INTERFACE VISUAL (UI)
# ==========================================
ctk.set_appearance_mode("dark")

app = ctk.CTk()
app.geometry("850x800") 
app.title("HT STUDIO")
app.configure(fg_color=BG_COLOR)
app.protocol("WM_DELETE_WINDOW", fechar_app) 

titulo = ctk.CTkLabel(app, text="HT STUDIO // BACKTRACKING", font=("Impact", 36), text_color=TEXT_MAIN)
titulo.pack(pady=(20, 5))
sub_titulo = ctk.CTkLabel(app, text="[ SYSTEM ONLINE ]", font=("Courier New", 12, "bold"), text_color=RED_ACCENT)
sub_titulo.pack(pady=(0, 10))

tabview = ctk.CTkTabview(app, fg_color=BG_COLOR, 
                         segmented_button_selected_color=RED_ACCENT, 
                         segmented_button_selected_hover_color=RED_HOVER,
                         segmented_button_unselected_color=FRAME_COLOR,
                         segmented_button_unselected_hover_color="#333333",
                         text_color=TEXT_MAIN, corner_radius=0)
tabview.pack(padx=20, pady=5, fill="both", expand=True)

aba_home = tabview.add("HOME")
aba_busca = tabview.add("NETWORK")
aba_biblioteca = tabview.add("ARCHIVE")
aba_player = tabview.add("PLAYER")
aba_board = tabview.add("MESSAGE BOARD")

# ----------------------------------------------------------------------
# ABA 0: HOME / DASHBOARD
# ----------------------------------------------------------------------
# Lógica Inteligente para a Imagem
caminho_logo = os.path.join(pasta_script, "logo.png")
if os.path.exists(caminho_logo):
    try:
        # Se você jogar um logo.png na pasta, ele carrega aqui!
        imagem_logo = ctk.CTkImage(light_image=Image.open(caminho_logo), dark_image=Image.open(caminho_logo), size=(400, 150))
        lbl_logo = ctk.CTkLabel(aba_home, text="", image=imagem_logo)
        lbl_logo.pack(pady=(30, 20))
    except Exception:
        ctk.CTkLabel(aba_home, text="[ ERRO AO CARREGAR LOGO.PNG ]", font=("Impact", 24), text_color=TEXT_MUTED).pack(pady=(40, 30))
else:
    # Se não tiver imagem, mostra esse texto de instrução
    frame_placeholder = ctk.CTkFrame(aba_home, fg_color=FRAME_COLOR, width=400, height=150, corner_radius=0, border_width=1, border_color="#333333")
    frame_placeholder.pack(pady=(30, 20))
    frame_placeholder.pack_propagate(False) # Força o tamanho do quadrado
    ctk.CTkLabel(frame_placeholder, text="[ INSIRA UMA IMAGEM 'logo.png' NA PASTA ]", font=("Courier New", 12), text_color=TEXT_MUTED).pack(expand=True)

# Painel de LATEST TRANSMISSION
frame_latest = ctk.CTkFrame(aba_home, fg_color=FRAME_COLOR, corner_radius=0, border_width=1, border_color=RED_ACCENT)
frame_latest.pack(pady=10, padx=40, fill="x")

ctk.CTkLabel(frame_latest, text="LATEST TRANSMISSION", font=("Impact", 18), text_color=RED_ACCENT).pack(pady=(15, 5), anchor="w", padx=20)
ctk.CTkLabel(frame_latest, text=mensagens[0]["titulo"], font=("Arial Black", 14), text_color=TEXT_MAIN).pack(anchor="w", padx=20)
ctk.CTkLabel(frame_latest, text=mensagens[0]["texto"], font=("Courier New", 12), text_color="#a0a0a0", wraplength=600, justify="left").pack(pady=(5, 15), anchor="w", padx=20)

# Painel de SYSTEM STATUS
frame_status_sys = ctk.CTkFrame(aba_home, fg_color="transparent")
frame_status_sys.pack(pady=20, padx=40, fill="x")

ctk.CTkLabel(frame_status_sys, text="SYSTEM STATUS:", font=("Impact", 16), text_color=TEXT_MAIN).pack(side="left")
lbl_status_arquivos = ctk.CTkLabel(frame_status_sys, text="SCANNING...", font=("Courier New", 14, "bold"), text_color=RED_ACCENT)
lbl_status_arquivos.pack(side="right")

# ----------------------------------------------------------------------
# ABA BOARD, NETWORK, BIBLIOTECA E PLAYER (LÓGICA MANTIDA)
# ----------------------------------------------------------------------

# -- BOARD --
ctk.CTkLabel(aba_board, text="INCOMING TRANSMISSIONS", font=("Impact", 20), text_color=TEXT_MAIN).pack(pady=15)

# Seção para adicionar nova mensagem
frame_add_msg = ctk.CTkFrame(aba_board, fg_color=FRAME_COLOR, corner_radius=0, border_width=1, border_color="#333333")
frame_add_msg.pack(pady=10, padx=20, fill="x")

ctk.CTkLabel(frame_add_msg, text="ADD NEW MESSAGE", font=("Impact", 16), text_color=TEXT_MAIN).pack(pady=(10, 5))

entry_data = ctk.CTkEntry(frame_add_msg, placeholder_text="DATA (e.g., 14/MAR/2026)", fg_color=BG_COLOR, border_color=RED_ACCENT, corner_radius=0)
entry_data.pack(pady=5, padx=10, fill="x")

entry_tag = ctk.CTkEntry(frame_add_msg, placeholder_text="TAG (e.g., [ MISSION ])", fg_color=BG_COLOR, border_color=RED_ACCENT, corner_radius=0)
entry_tag.pack(pady=5, padx=10, fill="x")

entry_titulo = ctk.CTkEntry(frame_add_msg, placeholder_text="TÍTULO", fg_color=BG_COLOR, border_color=RED_ACCENT, corner_radius=0)
entry_titulo.pack(pady=5, padx=10, fill="x")

entry_texto = ctk.CTkTextbox(frame_add_msg, fg_color=BG_COLOR, border_color=RED_ACCENT, corner_radius=0, wrap="word")
entry_texto.pack(pady=5, padx=10, fill="x", expand=True)

def adicionar_mensagem():
    data = entry_data.get()
    tag = entry_tag.get()
    titulo = entry_titulo.get()
    texto = entry_texto.get("1.0", "end-1c")
    if not (data and tag and titulo and texto):
        return  # Não adicionar se vazio
    nova_msg = {"data": data, "tag": tag, "titulo": titulo, "texto": texto}
    mensagens.insert(0, nova_msg)  # Adicionar no topo
    salvar_noticias(mensagens)
    # Limpar campos
    entry_data.delete(0, 'end')
    entry_tag.delete(0, 'end')
    entry_titulo.delete(0, 'end')
    entry_texto.delete("1.0", "end")
    # Recarregar UI
    atualizar_interface_mensagens()

botao_add_msg = ctk.CTkButton(frame_add_msg, text="ADD MESSAGE", font=("Arial Black", 12), command=adicionar_mensagem, fg_color=RED_ACCENT, hover_color=RED_HOVER, corner_radius=0)
botao_add_msg.pack(pady=(5, 10), padx=10)

frame_posts = ctk.CTkScrollableFrame(aba_board, fg_color=BG_COLOR, corner_radius=0)
frame_posts.pack(pady=5, padx=20, fill="both", expand=True)
def atualizar_interface_mensagens():
    # Recarregar posts na UI
    for widget in frame_posts.winfo_children():
        widget.destroy()
    for msg in mensagens:
        card_msg = ctk.CTkFrame(frame_posts, fg_color=FRAME_COLOR, corner_radius=0, border_width=1, border_color="#333333")
        card_msg.pack(pady=10, padx=10, fill="x")
        header_post = ctk.CTkFrame(card_msg, fg_color="transparent")
        header_post.pack(fill="x", padx=15, pady=(15, 5))
        ctk.CTkLabel(header_post, text=msg["data"], font=("Courier New", 12, "bold"), text_color=TEXT_MUTED).pack(side="left")
        ctk.CTkLabel(header_post, text=msg["tag"], font=("Courier New", 12, "bold"), text_color=RED_ACCENT).pack(side="right")
        ctk.CTkLabel(card_msg, text=msg["titulo"], font=("Impact", 18), text_color=TEXT_MAIN, anchor="w").pack(fill="x", padx=15, pady=0)
        ctk.CTkLabel(card_msg, text=msg["texto"], font=("Courier New", 13), text_color="#a0a0a0", anchor="w", justify="left", wraplength=600).pack(fill="x", padx=15, pady=(5, 15))

# -- NETWORK --
entry_busca = ctk.CTkEntry(aba_busca, placeholder_text="QUERY...", fg_color=FRAME_COLOR, border_color=RED_ACCENT, corner_radius=0)
entry_busca.pack(pady=(25, 5), fill="x", padx=40)
menu_busca_inst = ctk.CTkOptionMenu(aba_busca, values=["Guitarra", "Baixo", "Bateria", "Vocal"], fg_color=FRAME_COLOR, button_color=RED_ACCENT, button_hover_color=RED_HOVER, corner_radius=0)
menu_busca_inst.pack(pady=5, fill="x", padx=40)
botao_buscar = ctk.CTkButton(aba_busca, text="SCAN", font=("Arial Black", 14), command=buscar_no_youtube, fg_color=RED_ACCENT, hover_color=RED_HOVER, corner_radius=0)
botao_buscar.pack(pady=20, padx=40)
label_status = ctk.CTkLabel(aba_busca, text="STANDBY", font=("Courier New", 12, "bold"), text_color=TEXT_MUTED)
label_status.pack(pady=5)
frame_lista = ctk.CTkScrollableFrame(aba_busca, height=300, fg_color=BG_COLOR, corner_radius=0) 
frame_lista.pack(pady=10, padx=20, fill="both", expand=True)

# -- BIBLIOTECA --
ctk.CTkLabel(aba_biblioteca, text="LOCAL DRIVES", font=("Impact", 20), text_color=TEXT_MAIN).pack(pady=15)
frame_lista_bib = ctk.CTkScrollableFrame(aba_biblioteca, height=450, fg_color=BG_COLOR, corner_radius=0)
frame_lista_bib.pack(pady=10, padx=20, fill="both", expand=True)
atualizar_lista_biblioteca()

# -- PLAYER --
lista_dispositivos = obter_dispositivos_saida()
frame_rotas = ctk.CTkFrame(aba_player, fg_color=FRAME_COLOR, corner_radius=0)
frame_rotas.pack(pady=10, padx=20, fill="x")
frame_rotas.grid_columnconfigure(0, weight=1)
frame_rotas.grid_columnconfigure(1, weight=1)
ctk.CTkLabel(frame_rotas, text="MAIN OUT:", font=("Arial Black", 10), text_color=TEXT_MUTED).grid(row=0, column=0, padx=20, pady=(10, 0), sticky="w")
menu_musica = ctk.CTkOptionMenu(frame_rotas, values=lista_dispositivos, fg_color=BG_COLOR, button_color=RED_ACCENT, button_hover_color=RED_HOVER, corner_radius=0)
menu_musica.grid(row=1, column=0, padx=20, pady=(0, 10), sticky="ew")
ctk.CTkLabel(frame_rotas, text="CLICK OUT:", font=("Arial Black", 10), text_color=TEXT_MUTED).grid(row=0, column=1, padx=20, pady=(10, 0), sticky="w")
menu_metronomo = ctk.CTkOptionMenu(frame_rotas, values=lista_dispositivos, fg_color=BG_COLOR, button_color=RED_ACCENT, button_hover_color=RED_HOVER, corner_radius=0)
menu_metronomo.grid(row=1, column=1, padx=20, pady=(0, 10), sticky="ew")

lbl_nome_musica = ctk.CTkLabel(aba_player, text="NO TRACK LOADED", font=("Impact", 22), text_color=TEXT_MAIN, wraplength=700)
lbl_nome_musica.pack(pady=(15, 5), fill="x", padx=20)
lbl_status_player = ctk.CTkLabel(aba_player, text="", font=("Courier New", 12, "bold"))
lbl_status_player.pack()

frame_progresso = ctk.CTkFrame(aba_player, fg_color="transparent")
frame_progresso.pack(fill="x", padx=40, pady=5)
lbl_tempo_atual = ctk.CTkLabel(frame_progresso, text="0:00", font=("Courier New", 12, "bold"))
lbl_tempo_atual.pack(side="left")
lbl_tempo_total = ctk.CTkLabel(frame_progresso, text="0:00", font=("Courier New", 12, "bold"))
lbl_tempo_total.pack(side="right")
slider_progresso = ctk.CTkSlider(frame_progresso, from_=0, to=100, command=alterar_progresso, button_color=TEXT_MAIN, button_hover_color=RED_HOVER, progress_color=RED_ACCENT)
slider_progresso.set(0)
slider_progresso.pack(side="left", fill="x", expand=True, padx=15)

frame_botoes = ctk.CTkFrame(aba_player, fg_color="transparent")
frame_botoes.pack(pady=5)
botao_play = ctk.CTkButton(frame_botoes, text="PLAY", font=("Arial Black", 16), width=140, height=40, state="disabled", fg_color=FRAME_COLOR, hover_color=RED_HOVER, corner_radius=0, command=tocar_audio)
botao_play.pack(side="left", padx=15)
botao_stop = ctk.CTkButton(frame_botoes, text="STOP", font=("Arial Black", 16), width=140, height=40, fg_color=FRAME_COLOR, hover_color=RED_ACCENT, corner_radius=0, command=parar_audio)
botao_stop.pack(side="left", padx=15)

frame_mixer = ctk.CTkFrame(aba_player, fg_color=FRAME_COLOR, corner_radius=0, border_width=1, border_color="#333333")
frame_mixer.pack(pady=10, padx=20, fill="x")
linha_vol_musica = ctk.CTkFrame(frame_mixer, fg_color="transparent")
linha_vol_musica.pack(pady=(15, 5), padx=10, fill="x")
ctk.CTkLabel(linha_vol_musica, text="MASTER VOL:", font=("Arial Black", 10)).pack(side="left", padx=(0, 10))
slider_volume = ctk.CTkSlider(linha_vol_musica, from_=0, to=100, command=atualizar_volume, button_color=TEXT_MAIN, button_hover_color=RED_HOVER, progress_color=RED_ACCENT)
slider_volume.set(100)
slider_volume.pack(side="left", fill="x", expand=True, padx=10)

linha_metro = ctk.CTkFrame(frame_mixer, fg_color="transparent")
linha_metro.pack(pady=5, padx=10, fill="x")
switch_metronomo = ctk.CTkSwitch(linha_metro, text="CLICK", font=("Arial Black", 10), progress_color=RED_ACCENT, button_color=TEXT_MAIN, button_hover_color=RED_HOVER)
switch_metronomo.pack(side="left", padx=(0, 15))
entry_bpm = ctk.CTkEntry(linha_metro, placeholder_text="BPM", width=60, fg_color=BG_COLOR, border_color=RED_ACCENT, corner_radius=0)
entry_bpm.pack(side="left", padx=(0, 15))
btn_salvar_preset = ctk.CTkButton(linha_metro, text="SAVE DATA", font=("Arial Black", 10), width=90, fg_color="#333333", hover_color=RED_ACCENT, corner_radius=0, command=salvar_preset)
btn_salvar_preset.pack(side="left")

linha_vol_metro = ctk.CTkFrame(frame_mixer, fg_color="transparent")
linha_vol_metro.pack(pady=(5, 15), padx=10, fill="x")
ctk.CTkLabel(linha_vol_metro, text="CLICK VOL:", font=("Arial Black", 10)).pack(side="left", padx=(0, 15))
slider_vol_metro = ctk.CTkSlider(linha_vol_metro, from_=0, to=100, command=atualizar_volume_metronomo, button_color=TEXT_MAIN, button_hover_color=RED_HOVER, progress_color=RED_ACCENT)
slider_vol_metro.set(100)
slider_vol_metro.pack(side="left", fill="x", expand=True, padx=10)

app.mainloop()