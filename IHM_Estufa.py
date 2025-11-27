import tkinter as tk
from tkinter import ttk, messagebox
from tkinter import font as tkfont
import serial
import serial.tools.list_ports

BAUD_RATE = 9600
ser = None  # conexão serial

# ================== FUNÇÕES SERIAL ==================

def listar_portas():
    ports = [p.device for p in serial.tools.list_ports.comports()]
    combo_port['values'] = ports
    if ports and combo_port.get() == "":
        combo_port.set(ports[0])
    elif not ports:
        combo_port.set("")
    status_var.set("Portas atualizadas")

def conectar():
    global ser
    port = combo_port.get().strip()
    if not port:
        messagebox.showwarning("Aviso", "Selecione uma porta serial.")
        return
    try:
        ser = serial.Serial(port, BAUD_RATE, timeout=0.05)
        status_var.set(f"Conectado em {port}")
    except serial.SerialException as e:
        ser = None
        status_var.set(f"Falha ao conectar: {e}")

def desconectar():
    global ser
    if ser is not None:
        try:
            ser.close()
        except:
            pass
    ser = None
    status_var.set("Desconectado")

def enviar_setpoints():
    global ser
    if ser is None or not ser.is_open:
        status_var.set("Não conectado")
        return
    try:
        temp_sp = int(temp_sp_var.get())
        soil_sp = float(soil_sp_var.get().replace(",", "."))
    except ValueError:
        status_var.set("Setpoints inválidos")
        return

    cmd = f"SET,{temp_sp},{soil_sp:.2f}\n"
    try:
        ser.write(cmd.encode("utf-8"))
        status_var.set(f"Enviado: {cmd.strip()}")
    except Exception as e:
        status_var.set(f"Erro ao enviar: {e}")

def ler_serial():
    global ser
    if ser is not None and ser.is_open:
        try:
            while True:
                line = ser.readline().decode("utf-8", errors="ignore").strip()
                if not line:
                    break
                processar_linha(line)
        except Exception as e:
            status_var.set(f"Erro leitura: {e}")

    root.after(100, ler_serial)   # 100 ms

# ================== FUNÇÕES DE COR ==================

def cor_temp(temp, sp):
    """Verde se perto do setpoint, vermelho se fora."""
    if sp is None:
        return "#555555"
    if abs(temp - sp) <= 1:   # faixa boa ±1 °C
        return "#b00020"      # vermelho
    else:
        return "#1e8c3a"      # verde

def cor_solo(umi, sp):
    """Verde se perto do setpoint, vermelho se muito diferente."""
    if sp is None:
        return "#555555"
    margem = 0.05
    if abs(umi - sp) <= margem:
        return "#1e8c3a"      # bom
    else:
        return "#b00020"      # ruim

def cor_luz(status_txt):
    """
    Uma cor para cada faixa de luz:
    MUITO_CLARO, CLARO, LUMINOSO, PENUMBRA, ESCURO
    """
    s = status_txt.upper()
    if s == "MUITO_CLARO":
        return "#ff9800"      # laranja forte
    if s == "CLARO":
        return "#1e8c3a"      # verde
    if s == "LUMINOSO":
        return "#4caf50"      # verde mais claro
    if s == "PENUMBRA":
        return "#1976d2"      # azul
    if s == "ESCURO":
        return "#b00020"      # vermelho
    return "#555555"          # padrão

# ================== PROCESSAMENTO DE LINHA ==================

def processar_linha(line: str):
    if line.startswith("DATA"):
        parts = line.split(",")
        # DATA,temp,hum,luz_adc,luz_status,solo%,temp_sp,solo_sp,fan,pump
        if len(parts) >= 10:
            try:
                temp          = int(parts[1])
                hum_ar        = int(parts[2])
                luz_adc       = int(parts[3])
                luz_status_str= parts[4]
                solo_percent  = float(parts[5])
                temp_sp_pico  = int(parts[6])
                soil_sp_pico  = float(parts[7])
                fan_state     = int(parts[8])
                pump_state    = int(parts[9])

                # textos
                temp_var.set(f"{temp} °C")
                hum_ar_var.set(f"{hum_ar} %")
                luz_var.set(f"{luz_status_str} (ADC {luz_adc})")
                solo_var.set(f"{solo_percent:.2f}")

                pico_temp_sp_var.set(f"{temp_sp_pico} °C")
                pico_soil_sp_var.set(f"{soil_sp_pico:.2f}")

                vent_status_var.set("Ligado" if fan_state else "Desligado")
                bomba_status_var.set("Ligada" if pump_state else "Desligada")

                vent_label.configure(foreground="#1e8c3a" if fan_state else "#b00020")
                bomba_label.configure(foreground="#1e8c3a" if pump_state else "#b00020")

                # cores apenas (sem texto extra de status)
                temp_color = cor_temp(temp, temp_sp_pico)
                solo_color = cor_solo(solo_percent, soil_sp_pico)
                luz_color  = cor_luz(luz_status_str)

                temp_value_label.configure(foreground=temp_color)
                solo_value_label.configure(foreground=solo_color)
                luz_value_label.configure(foreground=luz_color)

                status_var.set("Dados atualizados")
            except ValueError:
                status_var.set(f"Linha inválida: {line}")
        else:
            status_var.set(f"Linha incompleta: {line}")
    elif line:
        status_var.set(f"RX: {line}")

def on_close():
    desconectar()
    root.destroy()

# ================== INTERFACE GRÁFICA ==================

root = tk.Tk()
root.title("IHM Estufa - Raspberry Pi Pico")
root.geometry("700x490")
root.minsize(650, 480)
root.configure(bg="#f0f2f5")

root.columnconfigure(0, weight=1)
root.rowconfigure(0, weight=1)

# ---- fontes base (escaláveis) ----
base_font  = tkfont.Font(family="Segoe UI", size=10)
title_font = tkfont.Font(family="Segoe UI", size=10, weight="bold")
value_font = tkfont.Font(family="Segoe UI", size=11)
small_font = tkfont.Font(family="Segoe UI", size=9)

style = ttk.Style()
style.theme_use("clam")

style.configure("TFrame", background="#f0f2f5")
style.configure("TLabel", background="#f0f2f5", font=base_font)

# >>> NOVO: estilos com fonte explícita <<<
style.configure("TButton", font=small_font)
style.configure("TCombobox", font=base_font)

style.configure("Title.TLabel", font=title_font)
style.configure("Value.TLabel", font=value_font)
style.configure("Status.TLabel", background="#e0e3eb", font=small_font)

style.configure("Accent.TButton", font=small_font)
style.map("Accent.TButton",
          background=[("!disabled", "#4CAF50"), ("pressed", "#3e8e41")],
          foreground=[("!disabled", "white")])

style.configure("Card.TLabelframe", background="#f7f7fb", font=title_font)
style.configure("Card.TLabelframe.Label", background="#f7f7fb", font=title_font)


style.configure("Card.TLabelframe", background="#f7f7fb", font=title_font)
style.configure("Card.TLabelframe.Label", background="#f7f7fb", font=title_font)

main = ttk.Frame(root, padding=8, style="TFrame")
main.grid(row=0, column=0, sticky="nsew")
for r in range(3):
    main.rowconfigure(r, weight=1)
main.rowconfigure(3, weight=0)
main.columnconfigure(0, weight=1)

# ---- CONEXÃO ----
frame_conn = ttk.LabelFrame(main, text=" Conexão ", padding=6,
                            style="Card.TLabelframe")
frame_conn.grid(row=0, column=0, sticky="nsew")
for c in range(3):
    frame_conn.columnconfigure(c, weight=1)

ttk.Label(frame_conn, text="Porta serial:", style="Title.TLabel")\
    .grid(row=0, column=0, sticky="w", padx=(0,4))
combo_port = ttk.Combobox(frame_conn, state="readonly", width=14)
combo_port.grid(row=0, column=1, sticky="ew")
btn_refresh = ttk.Button(frame_conn, text="Atualizar", command=listar_portas)
btn_refresh.grid(row=0, column=2, padx=(4,0))

btn_conectar = ttk.Button(frame_conn, text="Conectar",
                          command=conectar, style="Accent.TButton")
btn_desconectar = ttk.Button(frame_conn, text="Desconectar")
btn_conectar.grid(row=1, column=1, sticky="ew", pady=(4,0))
btn_desconectar.grid(row=1, column=2, sticky="ew", pady=(4,0))

# ---- LEITURAS ----
frame_read = ttk.LabelFrame(main, text=" Leituras em tempo real ",
                            padding=6, style="Card.TLabelframe")
frame_read.grid(row=1, column=0, sticky="nsew", pady=(6,0))
for c in range(2):
    frame_read.columnconfigure(c, weight=1)

temp_var   = tk.StringVar(value="-- °C")
hum_ar_var = tk.StringVar(value="-- %")
luz_var    = tk.StringVar(value="--")
solo_var   = tk.StringVar(value="--")

# temperatura
ttk.Label(frame_read, text="Temperatura ar:", style="Title.TLabel")\
    .grid(row=0, column=0, sticky="w")
temp_value_label = ttk.Label(frame_read, textvariable=temp_var,
                             style="Value.TLabel")
temp_value_label.grid(row=0, column=1, sticky="w")

# umidade ar
ttk.Label(frame_read, text="Umidade ar:", style="Title.TLabel")\
    .grid(row=1, column=0, sticky="w")
hum_value_label = ttk.Label(frame_read, textvariable=hum_ar_var,
                            style="Value.TLabel")
hum_value_label.grid(row=1, column=1, sticky="w")

# luz
ttk.Label(frame_read, text="Luz:", style="Title.TLabel")\
    .grid(row=2, column=0, sticky="w")
luz_value_label = ttk.Label(frame_read, textvariable=luz_var,
                            style="Value.TLabel")
luz_value_label.grid(row=2, column=1, sticky="w")

# solo
ttk.Label(frame_read, text="Umidade solo:", style="Title.TLabel")\
    .grid(row=3, column=0, sticky="w")
solo_value_label = ttk.Label(frame_read, textvariable=solo_var,
                             style="Value.TLabel")
solo_value_label.grid(row=3, column=1, sticky="w")

# ventilador / bomba
vent_status_var  = tk.StringVar(value="Desconhecido")
bomba_status_var = tk.StringVar(value="Desconhecido")

ttk.Label(frame_read, text="Ventilador:", style="Title.TLabel")\
    .grid(row=4, column=0, sticky="w", pady=(4,0))
vent_label = ttk.Label(frame_read, textvariable=vent_status_var,
                       style="Value.TLabel")
vent_label.grid(row=4, column=1, sticky="w", pady=(4,0))

ttk.Label(frame_read, text="Bomba:", style="Title.TLabel")\
    .grid(row=5, column=0, sticky="w")
bomba_label = ttk.Label(frame_read, textvariable=bomba_status_var,
                        style="Value.TLabel")
bomba_label.grid(row=5, column=1, sticky="w")

# ---- SETPOINTS ----
frame_sp = ttk.LabelFrame(main, text=" Setpoints ",
                          padding=6, style="Card.TLabelframe")
frame_sp.grid(row=2, column=0, sticky="nsew", pady=(6,0))
for c in range(3):
    frame_sp.columnconfigure(c, weight=1)

pico_temp_sp_var = tk.StringVar(value="-- °C")
pico_soil_sp_var = tk.StringVar(value="--")

ttk.Label(frame_sp, text="SP Temp (Pico):", style="Title.TLabel")\
    .grid(row=0, column=0, sticky="w")
ttk.Label(frame_sp, textvariable=pico_temp_sp_var)\
    .grid(row=0, column=1, sticky="w")

ttk.Label(frame_sp, text="SP Solo (Pico):", style="Title.TLabel")\
    .grid(row=1, column=0, sticky="w")
ttk.Label(frame_sp, textvariable=pico_soil_sp_var)\
    .grid(row=1, column=1, sticky="w")

temp_sp_var = tk.StringVar(value="25")
soil_sp_var = tk.StringVar(value="0.30")

ttk.Label(frame_sp, text="Novo SP Temp (°C):")\
    .grid(row=2, column=0, sticky="w", pady=(4,0))
entry_temp_sp = ttk.Entry(frame_sp, textvariable=temp_sp_var, width=10)
entry_temp_sp.grid(row=2, column=1, sticky="w", pady=(4,0))

ttk.Label(frame_sp, text="Novo SP Solo:")\
    .grid(row=3, column=0, sticky="w")
entry_soil_sp = ttk.Entry(frame_sp, textvariable=soil_sp_var, width=10)
entry_soil_sp.grid(row=3, column=1, sticky="w")

btn_enviar_sp = ttk.Button(frame_sp, text="Enviar SP",
                           command=enviar_setpoints, style="Accent.TButton")
btn_enviar_sp.grid(row=2, column=2, rowspan=2, sticky="nsew",
                   padx=(8,0), pady=(4,0))

# ---- STATUS BAR ----
status_var = tk.StringVar(value="Desconectado")
status_bar = ttk.Label(main, textvariable=status_var,
                       style="Status.TLabel", anchor="w")
status_bar.grid(row=3, column=0, sticky="ew", pady=(4,0))

# ================== FONTES RESPONSIVAS ==================

def atualizar_fontes(event=None):
    w = root.winfo_width()
    h = root.winfo_height()
    escala = min(w / 700.0, h / 460.0)

    base_font.configure(size=max(8, int(10 * escala)))
    title_font.configure(size=max(9, int(11 * escala)))
    value_font.configure(size=max(10, int(12 * escala)))
    small_font.configure(size=max(8, int(9 * escala)))

    # também aplicar fonte nos Entry de SP, para ficarem proporcionais
    entry_temp_sp.configure(font=value_font)
    entry_soil_sp.configure(font=value_font)

root.bind("<Configure>", atualizar_fontes)

root.protocol("WM_DELETE_WINDOW", on_close)

# inicialização
listar_portas()
root.after(100, ler_serial)
root.mainloop()
