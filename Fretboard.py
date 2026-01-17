import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import math
import struct
import wave
import io
import os
import platform
import subprocess
import tempfile
import threading

# =============================================================================
# 1. MOTOR DE TEORIA MUSICAL (MANTIDO)
# =============================================================================

class MusicTheory:
    CHROMATIC = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
    TUNING_MIDI = [40, 45, 50, 55, 59, 64] 
    TUNING_INDICES = [4, 9, 2, 7, 11, 4]  

    SCALES = {
        'Maior (Jônio)':         [0, 2, 4, 5, 7, 9, 11],
        'Menor Natural (Eólio)': [0, 2, 3, 5, 7, 8, 10],
        'Pentatônica Maior':     [0, 2, 4, 7, 9],
        'Pentatônica Menor':     [0, 3, 5, 7, 10],
        'Blues Menor':           [0, 3, 5, 6, 7, 10],
        'Dórico':                [0, 2, 3, 5, 7, 9, 10],
        'Mixolídio':             [0, 2, 4, 5, 7, 9, 10],
        'Lídio':                 [0, 2, 4, 6, 7, 9, 11],
        'Frígio':                [0, 1, 3, 5, 7, 8, 10],
        'Lócrio':                [0, 1, 3, 5, 6, 8, 10],
        'Harmônica Menor':       [0, 2, 3, 5, 7, 8, 11],
        'Melódica Menor':        [0, 2, 3, 5, 7, 9, 11]
    }

    @staticmethod
    def get_chromatic_scale(root_note):
        if root_note not in MusicTheory.CHROMATIC:
            return MusicTheory.CHROMATIC
        root_idx = MusicTheory.CHROMATIC.index(root_note)
        return MusicTheory.CHROMATIC[root_idx:] + MusicTheory.CHROMATIC[:root_idx]

    @staticmethod
    def get_scale_data(root, scale_name):
        chromatic_rot = MusicTheory.get_chromatic_scale(root)
        if not chromatic_rot: return [], []
        intervals = MusicTheory.SCALES.get(scale_name, [0, 2, 4, 5, 7, 9, 11])
        valid_intervals = [i for i in intervals if i < len(chromatic_rot)]
        scale_notes_names = [chromatic_rot[i] for i in valid_intervals]
        active_indices = [MusicTheory.CHROMATIC.index(n) for n in scale_notes_names]
        return scale_notes_names, active_indices

    @staticmethod
    def get_diatonic_chord_map(scale_notes_names, degree_index, extensions):
        if not scale_notes_names: return {}, [], ""
        scale_len = len(scale_notes_names)
        chord_map = {} 
        chord_indices_list = []
        
        def add_interval(offset, label):
            idx_in_scale = (degree_index + offset) % scale_len
            note_name = scale_notes_names[idx_in_scale]
            chromatic_idx = MusicTheory.CHROMATIC.index(note_name)
            chord_map[chromatic_idx] = label
            chord_indices_list.append(chromatic_idx)

        add_interval(0, 'R')
        if extensions.get('3'): add_interval(2, '3')
        if extensions.get('5'): add_interval(4, '5')
        if extensions.get('7'): add_interval(6, '7')
        if extensions.get('9'): add_interval(1, '9')
        if extensions.get('11'): add_interval(3, '11')
        
        root_name = scale_notes_names[degree_index % scale_len]
        return chord_map, chord_indices_list, root_name

    @staticmethod
    def get_scale_info_text(root, scale_name, scale_notes):
        if not scale_notes: return ""
        roman_numerals = ["I", "II", "III", "IV", "V", "VI", "VII"]
        info_lines = []
        chords_str = []
        scale_len = len(scale_notes)
        for i in range(scale_len):
            if i >= len(roman_numerals): break 
            n1 = scale_notes[i]
            n3 = scale_notes[(i+2) % scale_len]
            n5 = scale_notes[(i+4) % scale_len]
            chords_str.append(f"{roman_numerals[i]}({n1}{n3}{n5})")
        info_lines.append(f"CAMPO HARMÔNICO: {'  |  '.join(chords_str)}")
        return "\n".join(info_lines)

# =============================================================================
# 2. MOTOR DE ÁUDIO NATIVO
# =============================================================================

class NativeSoundEngine:
    def __init__(self):
        self.system = platform.system()
        if self.system == "Windows":
            try:
                import winsound
                self.winsound = winsound
            except ImportError:
                self.winsound = None
        
    def generate_wav_bytes(self, frequencies, duration=1.0, sample_rate=44100):
        if not frequencies: return None
        n_samples = int(sample_rate * duration)
        amplitude = 32767 // len(frequencies) 
        wav_buffer = io.BytesIO()
        
        with wave.open(wav_buffer, 'w') as wav_file:
            wav_file.setnchannels(1) 
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            
            data = []
            two_pi = 2.0 * math.pi
            freq_factors = [(two_pi * f / sample_rate) for f in frequencies]
            
            for i in range(n_samples):
                sample_val = 0.0
                fade = 1.0
                if i > n_samples * 0.9:
                    fade = (n_samples - i) / (n_samples * 0.1)

                for factor in freq_factors:
                    sample_val += math.sin(i * factor)
                
                sample_int = int(sample_val * amplitude * fade)
                sample_int = max(-32767, min(32767, sample_int))
                data.append(struct.pack('<h', sample_int))
            
            wav_file.writeframes(b''.join(data))
            
        wav_buffer.seek(0)
        return wav_buffer.read()

    def play_notes(self, active_notes_set):
        if not active_notes_set: return
        frequencies = []
        for s_idx, fret in active_notes_set:
            tuning_idx = 5 - s_idx 
            open_midi = MusicTheory.TUNING_MIDI[tuning_idx]
            note_midi = open_midi + fret
            freq = 440.0 * (2.0 ** ((note_midi - 69.0) / 12.0))
            frequencies.append(freq)

        threading.Thread(target=self._play_thread, args=(frequencies,), daemon=True).start()

    def _play_thread(self, frequencies):
        wav_data = self.generate_wav_bytes(frequencies, duration=1.2)
        if not wav_data: return

        if self.system == "Windows" and self.winsound:
            self.winsound.PlaySound(wav_data, self.winsound.SND_MEMORY)
        else:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as f:
                f.write(wav_data)
                tmp_path = f.name
            try:
                if self.system == "Darwin": subprocess.run(["afplay", tmp_path])
                else: subprocess.run(["aplay", tmp_path])
            except Exception as e:
                print(f"Erro ao tocar: {e}")
            finally:
                try: os.remove(tmp_path)
                except: pass

# =============================================================================
# 3. INTERFACE GRÁFICA
# =============================================================================

class VoicingEngine:
    @staticmethod
    def find_playable_zones(chord_indices, tuning, fret_count=22):
        playable_zones = []
        window_size = 4
        for start_fret in range(0, fret_count - window_size):
            end_fret = start_fret + window_size
            notes_found = set()
            for s_idx, open_p in enumerate(tuning):
                for f in range(start_fret, end_fret + 1):
                    if ((open_p + f) % 12) in chord_indices:
                        notes_found.add((open_p + f) % 12)
            required = len(chord_indices)
            if required > 0 and len(notes_found) >= min(3, required): 
                 playable_zones.append((start_fret, end_fret))
        return playable_zones

class GuitarApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Visualizador Harmônico - Sistema de Presets Pro")
        self.geometry("1280x900")
        self.config(bg="#1e1e1e")
        
        self.sound_engine = NativeSoundEngine()
        
        # --- Variáveis de Estado ---
        self.var_root = tk.StringVar(value="A")
        self.var_scale = tk.StringVar(value="Dórico")
        self.var_mode = tk.BooleanVar(value=True) 
        self.var_degree = tk.StringVar(value="I")
        
        self.user_selection = set() 
        
        # --- Sistema de Presets ---
        self.presets = [] 
        self.current_preset_index = -1 # -1 significa nenhum preset selecionado (modo livre)

        # Checkboxes Intervalos
        self.degree_map = {"I":0, "II":1, "III":2, "IV":3, "V":4, "VI":5, "VII":6}
        self.chk_3 = tk.BooleanVar(value=True)
        self.chk_5 = tk.BooleanVar(value=True)
        self.chk_7 = tk.BooleanVar(value=True)
        self.chk_9 = tk.BooleanVar(value=False)
        self.chk_11 = tk.BooleanVar(value=False)
        
        self.interval_colors = {
            'R': '#ff3333', '3': '#00ff66', '5': '#0099ff', 
            '7': '#cc33ff', '9': '#ffaa00', '11': '#00eeee'
        }
        
        self.style = ttk.Style()
        self.style.theme_use('clam')
        self.init_ui()
        
        self.canvas.bind("<Button-1>", self.on_fretboard_click)
        self.draw_fretboard_structure()
        self.refresh_plot()

    def init_ui(self):
        # --- TOPO ---
        ctrl_frame = tk.Frame(self, bg="#2d2d2d", pady=10, padx=10)
        ctrl_frame.pack(fill=tk.X)
        
        # Tonalidade
        f_key = tk.LabelFrame(ctrl_frame, text="1. Tonalidade", bg="#2d2d2d", fg="#aaaaaa", padx=10)
        f_key.pack(side=tk.LEFT, padx=5, fill=tk.Y)
        ttk.Combobox(f_key, textvariable=self.var_root, values=MusicTheory.CHROMATIC, width=3, state="readonly").pack(side=tk.LEFT)
        ttk.Combobox(f_key, textvariable=self.var_scale, values=list(MusicTheory.SCALES.keys()), width=18, state="readonly").pack(side=tk.LEFT, padx=5)
        for w in f_key.winfo_children(): w.bind("<<ComboboxSelected>>", self.on_parameter_change)

        # Teoria
        f_chord = tk.LabelFrame(ctrl_frame, text="2. Guia Teórico", bg="#2d2d2d", fg="#aaaaaa", padx=10)
        f_chord.pack(side=tk.LEFT, padx=5, fill=tk.Y)
        tk.Label(f_chord, text="Grau:", bg="#2d2d2d", fg="white").pack(side=tk.LEFT)
        cb_deg = ttk.Combobox(f_chord, textvariable=self.var_degree, values=list(self.degree_map.keys()), width=3, state="readonly")
        cb_deg.pack(side=tk.LEFT, padx=5)
        cb_deg.bind("<<ComboboxSelected>>", self.on_parameter_change)
        
        # Player
        f_play = tk.LabelFrame(ctrl_frame, text="3. Player", bg="#2d2d2d", fg="#aaaaaa", padx=10)
        f_play.pack(side=tk.LEFT, padx=5, fill=tk.Y)
        
        btn_play = tk.Button(f_play, text="▶ TOCAR SELEÇÃO", bg="#4CAF50", fg="white", font=("Arial", 10, "bold"), command=self.play_selection)
        btn_play.pack(side=tk.LEFT, padx=5, pady=5)
        
        btn_clear = tk.Button(f_play, text="Limpar Notas", bg="#555", fg="white", command=self.clear_selection)
        btn_clear.pack(side=tk.LEFT, padx=5)

        # Checkboxes
        f_int = tk.Frame(f_chord, bg="#2d2d2d")
        f_int.pack(side=tk.LEFT, padx=10)
        def create_colored_check(parent, text, var, color_key):
            f = tk.Frame(parent, bg="#2d2d2d")
            f.pack(side=tk.LEFT, padx=4)
            tk.Label(f, text="█", fg=self.interval_colors[color_key], bg="#2d2d2d", font=("Arial", 8)).pack(side=tk.LEFT)
            ttk.Checkbutton(f, text=text, variable=var, command=self.on_parameter_change).pack(side=tk.LEFT)

        create_colored_check(f_int, "3ª", self.chk_3, '3')
        create_colored_check(f_int, "5ª", self.chk_5, '5')
        create_colored_check(f_int, "7ª", self.chk_7, '7')
        create_colored_check(f_int, "9ª", self.chk_9, '9')
        create_colored_check(f_int, "11ª", self.chk_11, '11')

        # --- CENTRO ---
        self.canvas = tk.Canvas(self, width=1200, height=350, bg="#121212", highlightthickness=0)
        self.canvas.pack(pady=10)
        
        # --- BASE ---
        bot_frame = tk.Frame(self, bg="#1e1e1e")
        bot_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        # Esquerda: Info
        info_frame = tk.Frame(bot_frame, bg="#222222", padx=15, pady=10)
        info_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        
        self.lbl_main_info = tk.Label(info_frame, text="", bg="#222222", fg="#ffffff", font=("Consolas", 14, "bold"))
        self.lbl_main_info.pack(anchor="w")
        self.lbl_scale_details = tk.Label(info_frame, text="", bg="#222222", fg="#dddddd", font=("Consolas", 10), justify=tk.LEFT)
        self.lbl_scale_details.pack(anchor="w", pady=5)
        self.legend_frame = tk.Frame(info_frame, bg="#222222")
        self.legend_frame.pack(anchor="w", pady=5)

        # Direita: Presets
        preset_frame = tk.LabelFrame(bot_frame, text="Meus Acordes (Presets)", bg="#2d2d2d", fg="#aaaaaa", padx=10, pady=10)
        preset_frame.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Lista
        self.lst_presets = tk.Listbox(preset_frame, bg="#333", fg="white", width=50, height=8, font=("Consolas", 10))
        self.lst_presets.pack(side=tk.LEFT, fill=tk.Y)
        self.lst_presets.bind('<<ListboxSelect>>', self.switch_preset)
        
        # Botões Preset
        btn_frame = tk.Frame(preset_frame, bg="#2d2d2d")
        btn_frame.pack(side=tk.LEFT, fill=tk.Y, padx=5)
        
        tk.Button(btn_frame, text="+ Novo Preset", bg="#0088cc", fg="white", command=self.create_new_preset).pack(pady=5, fill=tk.X)
        tk.Button(btn_frame, text="Deletar", bg="#cc0000", fg="white", command=self.delete_preset).pack(pady=5, fill=tk.X)

        # Variável de controle
        self.show_intervals = tk.BooleanVar(value=False)

        # (pode ser no frame 2 ou 3)
        ttk.Checkbutton(f_chord, text="Mostrar Intervalos (R, 3, 5...)", 
                        variable=self.show_intervals, command=self.refresh_plot).pack(side=tk.LEFT, padx=10)



    # --- LÓGICA DE PRESETS (A MÁGICA ACONTECE AQUI) ---

    def on_parameter_change(self, event=None):
        """Chamado sempre que um dropdown ou checkbox muda. Atualiza o plot e salva o preset atual."""
        self.refresh_plot()
        self.auto_save_current_preset()

    def on_fretboard_click(self, event):
        """Detecta clique corrigido: Zonas alinhadas aos trastes."""
        mx, my, wf, hs = self.metrics
        
        # --- Cálculo da Corda (Eixo Y) ---
        # Adiciona meia altura para centralizar o clique na linha da corda
        y_rel = event.y - my + (hs/2)
        string_idx = int(y_rel / hs)
        
        # --- Cálculo do Traste (Eixo X) ---
        # Se o mouse está à esquerda da margem (Nut), é a corda solta (Fret 0)
        if event.x < mx:
            fret = 0
        else:
            # Se está à direita, calcula a distância a partir do Nut
            # int(distancia / largura) dá o índice (0, 1, 2...)
            # Somamos 1 porque o espaço 0 visual é o Traste 1 físico
            fret = int((event.x - mx) / wf) + 1
        
        # Validação de limites
        if 0 <= string_idx < 6 and 0 <= fret <= 22:
            note_tuple = (string_idx, fret)
            
            if note_tuple in self.user_selection:
                self.user_selection.remove(note_tuple)
            else:
                self.user_selection.add(note_tuple)
                
            self.refresh_plot()
            self.auto_save_current_preset() # Salva automaticamente

    def get_current_state_dict(self):
        """Captura todo o estado da tela num dicionário."""
        return {
            'root': self.var_root.get(),
            'scale': self.var_scale.get(),
            'degree': self.var_degree.get(),
            'intervals': {
                '3': self.chk_3.get(), '5': self.chk_5.get(), 
                '7': self.chk_7.get(), '9': self.chk_9.get(), '11': self.chk_11.get()
            },
            'notes': list(self.user_selection)
        }

    def auto_save_current_preset(self):
        """Salva o estado atual no preset selecionado, se houver um."""
        if self.current_preset_index >= 0 and self.current_preset_index < len(self.presets):
            # Atualiza os dados do preset
            current_data = self.presets[self.current_preset_index]
            new_state = self.get_current_state_dict()
            
            # Mantém o nome original, atualiza o resto
            current_data.update(new_state)
            
            # Atualiza o nome na lista (pois TOM e GRAU podem ter mudado)
            display_name = self.format_preset_name(self.current_preset_index + 1, current_data['user_name'], new_state['root'], new_state['degree'])
            
            # Atualiza a lista visualmente sem disparar evento de seleção
            self.lst_presets.delete(self.current_preset_index)
            self.lst_presets.insert(self.current_preset_index, display_name)
            self.lst_presets.select_set(self.current_preset_index)

    def format_preset_name(self, index, user_name, root, degree):
        return f"Acorde {index} - {user_name} - {root} {degree}"

    def create_new_preset(self):
        # 1. Pergunta o nome
        user_name = simpledialog.askstring("Novo Preset", "Dê um nome para este acorde (ex: Funk Groove):")
        if not user_name: return # Cancelou
        
        # 2. Salva o anterior (garantia)
        self.auto_save_current_preset()
        
        # 3. Cria novo estado (baseado no que está na tela agora)
        state = self.get_current_state_dict()
        state['user_name'] = user_name
        
        # 4. Adiciona na lista
        self.presets.append(state)
        new_index = len(self.presets) - 1
        
        # 5. Formata nome
        display_name = self.format_preset_name(new_index + 1, user_name, state['root'], state['degree'])
        self.lst_presets.insert(tk.END, display_name)
        
        # 6. Seleciona o novo
        self.lst_presets.selection_clear(0, tk.END)
        self.lst_presets.select_set(new_index)
        self.current_preset_index = new_index

    def switch_preset(self, event):
        """Chamado ao clicar na lista. Carrega o preset sem tocar som."""
        selection = self.lst_presets.curselection()
        if not selection: return
        
        index = selection[0]
        
        # Evita recarregar se for o mesmo (mas salva antes de mudar se for diferente)
        if index == self.current_preset_index:
            return
            
        # O auto-save do anterior já foi feito na interação anterior, mas por segurança:
        # (Neste fluxo, o 'auto_save' roda a cada clique na tela, então está seguro)
        
        # Carrega o novo
        data = self.presets[index]
        self.current_preset_index = index
        
        # Aplica valores na UI (Sem disparar callbacks excessivos)
        self.var_root.set(data['root'])
        self.var_scale.set(data['scale'])
        self.var_degree.set(data['degree'])
        
        ints = data['intervals']
        self.chk_3.set(ints['3'])
        self.chk_5.set(ints['5'])
        self.chk_7.set(ints['7'])
        self.chk_9.set(ints['9'])
        self.chk_11.set(ints['11'])
        
        # Restaura notas
        self.user_selection = set(tuple(x) for x in data['notes'])
        
        # Atualiza visual (SEM TOCAR SOM)
        self.refresh_plot()

    def delete_preset(self):
        sel = self.lst_presets.curselection()
        if sel:
            idx = sel[0]
            self.lst_presets.delete(idx)
            self.presets.pop(idx)
            self.current_preset_index = -1
            self.refresh_plot()

    # --- FIM DA LÓGICA DE PRESETS ---

    def play_selection(self):
        if not self.user_selection:
            messagebox.showinfo("Player", "Nenhuma nota selecionada!")
            return
        self.sound_engine.play_notes(self.user_selection)

    def clear_selection(self):
        self.user_selection.clear()
        self.refresh_plot()
        self.auto_save_current_preset()

    def draw_legend(self, active_intervals=None):
        for widget in self.legend_frame.winfo_children(): widget.destroy()
        items = []
        items.append(("R (Tônica)", self.interval_colors['R']))
        
        if self.var_mode.get() and active_intervals:
            order = ['3', '5', '7', '9', '11']
            for interval in order:
                if interval in active_intervals:
                    items.append((f"{interval}ª", self.interval_colors[interval]))
        
        items.append(("SELEÇÃO (Tocar)", "white"))

        for txt, col in items:
            f = tk.Frame(self.legend_frame, bg="#222")
            f.pack(side=tk.LEFT, padx=8)
            if col == "white":
                c = tk.Canvas(f, width=14, height=14, bg="#222", highlightthickness=0)
                c.pack(side=tk.LEFT)
                c.create_oval(2,2,12,12, outline="white", width=2)
            else:
                tk.Canvas(f, width=12, height=12, bg=col, highlightthickness=0).pack(side=tk.LEFT)
            tk.Label(f, text=txt, bg="#222", fg="#aaa", font=("Arial", 9)).pack(side=tk.LEFT, padx=3)

    def draw_fretboard_structure(self):
        self.canvas.delete("structure")
        margin_x, margin_y = 50, 40
        w_fret = (1200 - 100) / (23)
        h_str = (350 - 80) / 5
        self.metrics = (margin_x, margin_y, w_fret, h_str)
        
        for i in range(23):
            x = margin_x + i * w_fret
            w = 4 if i==0 else 2
            c = "#aaaaaa" if i==0 else "#444444"
            self.canvas.create_line(x, margin_y, x, 350-margin_y, fill=c, width=w, tags="structure")
            if i>0: self.canvas.create_text(x-w_fret/2, 350-15, text=str(i), fill="#666666", tags="structure")
        for s in range(6):
            y = margin_y + s * h_str
            self.canvas.create_line(margin_x, y, 1200-margin_x+w_fret, y, fill="#888888", width=1+s*0.5, tags="structure")
        mid = 350/2
        for f in [3,5,7,9,12,15,17,19,21]:
            cx = margin_x + (f * w_fret) - (w_fret/2)
            if f==12:
                self.canvas.create_oval(cx-5, mid-h_str-5, cx+5, mid-h_str+5, fill="#222", outline="", tags="structure")
                self.canvas.create_oval(cx-5, mid+h_str-5, cx+5, mid+h_str+5, fill="#222", outline="", tags="structure")
            else:
                self.canvas.create_oval(cx-5, mid-5, cx+5, mid+5, fill="#222", outline="", tags="structure")

    def refresh_plot(self, event=None):
        self.canvas.delete("notes")
        self.canvas.delete("zones")
        self.canvas.delete("selection")
        
        root = self.var_root.get()
        scale_name = self.var_scale.get()
        is_theory_mode = self.var_mode.get()
        degree_str = self.var_degree.get()
        degree_idx = self.degree_map.get(degree_str, 0)
        
        # 1. Obtém dados da escala
        scale_notes, scale_indices = MusicTheory.get_scale_data(root, scale_name)
        
        chord_map = {}
        chord_indices = []
        chord_root_name = ""
        active_intervals = set()
        
        # 2. Atualiza texto informativo da escala
        scale_txt = MusicTheory.get_scale_info_text(root, scale_name, scale_notes)
        self.lbl_scale_details.config(text=scale_txt)

        # 3. Lógica do Modo Teoria (Acordes)
        if is_theory_mode and scale_notes:
            exts = {'3': self.chk_3.get(), '5': self.chk_5.get(), '7': self.chk_7.get(), '9': self.chk_9.get(), '11': self.chk_11.get()}
            chord_map, chord_indices, chord_root_name = MusicTheory.get_diatonic_chord_map(scale_notes, degree_idx, exts)
            active_intervals = set(chord_map.values())
            
            # Zonas Sugeridas (Box CAGED)
            zones = VoicingEngine.find_playable_zones(chord_indices, MusicTheory.TUNING_INDICES)
            mx, my, wf, hs = self.metrics
            for zs, ze in zones:
                x1 = mx + zs * wf
                x2 = mx + (ze + 1) * wf
                self.canvas.create_rectangle(x1, my-5, x2, 350-my+5, fill="#252525", outline="#444444", tags="zones")
            
            self.lbl_main_info.config(text=f"TEORIA: Grau {degree_str} ({chord_root_name}) | Selecione notas para tocar")
        else:
            self.lbl_main_info.config(text=f"ESCALA: {root} {scale_name}")

        # Atualiza a legenda
        self.draw_legend(active_intervals)

        # 4. Renderização das Notas no Braço
        root_idx_abs = MusicTheory.CHROMATIC.index(root)
        mx, my, wf, hs = self.metrics
        
        # Verifica se o usuário quer ver Intervalos (R, 3, 5) ou Notas (C, E, G)
        # Usa getattr para evitar erro caso você esqueça de criar a variável no __init__
        show_intervals = getattr(self, 'show_intervals', None) and self.show_intervals.get()

        for s_idx in range(6):
            open_val = MusicTheory.TUNING_INDICES[5 - s_idx]
            for fret in range(23):
                note_val = (open_val + fret) % 12
                
                # Coordenadas
                cx = mx + (fret * wf) - (wf/2)
                if fret == 0: cx = mx - 15
                cy = my + s_idx * hs
                
                is_in_scale = note_val in scale_indices
                
                # Definição do Texto da Bolinha (Nota ou Intervalo)
                label_text = MusicTheory.CHROMATIC[note_val] # Padrão: Nome da Nota
                
                if is_theory_mode:
                    if note_val in chord_map:
                        # É nota do acorde
                        interval_type = chord_map[note_val] # 'R', '3', '5'...
                        col = self.interval_colors[interval_type]
                        
                        # Se "Mostrar Intervalos" estiver ativado, muda o texto
                        if show_intervals:
                            label_text = interval_type if interval_type == 'R' else f"{interval_type}ª"
                        
                        self.draw_note(cx, cy, label_text, col, False)
                    
                    elif is_in_scale:
                        # É nota da escala (fantasma)
                        self.draw_note(cx, cy, label_text, "#333", True)
                else:
                    # Modo Escala (sem acorde)
                    if is_in_scale:
                        col = "#ff3333" if note_val == root_idx_abs else "#e6c200"
                        self.draw_note(cx, cy, label_text, col, False)

                # 5. Desenha Seleção Manual (Overlay Branco)
                if (s_idx, fret) in self.user_selection:
                    r = 16
                    self.canvas.create_oval(cx-r, cy-r, cx+r, cy+r, outline="white", width=3, tags="selection")
    def draw_note(self, x, y, txt, col, ghost=False):
        r = 6 if ghost else 13
        font_s = ("Arial", 7) if ghost else ("Arial", 9, "bold")
        out = "" if ghost else "black"
        txt_col = "gray" if ghost else "black"
        
        self.canvas.create_oval(x-r, y-r, x+r, y+r, fill=col, outline=out, tags="notes")
        self.canvas.create_text(x, y, text=txt, fill=txt_col, font=font_s, tags="notes")

if __name__ == "__main__":
    app = GuitarApp()
    app.mainloop()