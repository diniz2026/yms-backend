from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from io import BytesIO
import os
import secrets
import smtplib
from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
import psycopg2
from pydantic import BaseModel

# Importações do ReportLab para a geração do PDF
from reportlab.lib.pagesizes import landscape, letter
from reportlab.pdfgen import canvas

app = FastAPI(title="DINIZ - YMS Agendamento de Entregas")

DATABASE_URL = os.getenv("DATABASE_URL")

# Configurações de E-mail via Variáveis de Ambiente
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
SMTP_EMAIL = os.getenv("SMTP_EMAIL")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
NOTIFY_EMAIL = os.getenv("NOTIFY_EMAIL")
APP_URL = os.getenv("APP_URL", "https://seu-app.onrender.com")

# Configurações de Login do Administrador
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "diniz2026")

security = HTTPBasic()


def get_current_username(credentials: HTTPBasicCredentials = Depends(security)):
  correct_username = secrets.compare_digest(
      credentials.username, ADMIN_USERNAME
  )
  correct_password = secrets.compare_digest(
      credentials.password, ADMIN_PASSWORD
  )
  if not (correct_username and correct_password):
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Acesso negado. Credenciais administrativas inválidas.",
        headers={"WWW-Authenticate": "Basic"},
    )
  return credentials.username


def get_db_connection():
  if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL não configurada nas variáveis de ambiente.")
  return psycopg2.connect(DATABASE_URL, connect_timeout=10)


def close_db_resources(cur, conn):
  if cur is not None:
    try:
      cur.close()
    except Exception:
      pass
  if conn is not None:
    try:
      conn.close()
    except Exception:
      pass


def send_email_notification(schedule_data: dict):
  if not SMTP_EMAIL or not SMTP_PASSWORD or not NOTIFY_EMAIL:
    print(
        "AVISO: Configurações de e-mail não encontradas nas variáveis de"
        " ambiente."
    )
    return

  try:
    subject = (
        "📬 Novo Agendamento Pendente - "
        f"{schedule_data['supplier_name']}"
    )

    body_html = f"""
        <html>
        <body style="font-family: Arial, sans-serif; color: #333; line-height: 1.6;">
            <div style="max-width: 600px; margin: 0 auto; border: 1px solid #e0e0e0; border-radius: 8px; padding: 20px;">
                <h2 style="color: #0b192c; border-bottom: 3px solid #ffc107; padding-bottom: 10px; margin-top: 0;">
                     DINIZ FOODS - Novo Agendamento
                </h2>
                <p>Uma nova solicitação de agendamento foi registrada e está <strong>aguardando sua aprovação</strong>.</p>
                
                <table style="width: 100%; border-collapse: collapse; margin: 20px 0; background: #f9f9f9;">
                    <tr><td style="padding: 8px; border-bottom: 1px solid #eee;"><strong>Fornecedor:</strong></td><td style="padding: 8px; border-bottom: 1px solid #eee;">{schedule_data['supplier_name']}</td></tr>
                    <tr><td style="padding: 8px; border-bottom: 1px solid #eee;"><strong>Nota(s) Fiscal(is):</strong></td><td style="padding: 8px; border-bottom: 1px solid #eee; color: #0b192c; font-weight: bold;">{schedule_data.get('invoice_number', '-')}</td></tr>
                    <tr><td style="padding: 8px; border-bottom: 1px solid #eee;"><strong>Contato Preferencial:</strong></td><td style="padding: 8px; border-bottom: 1px solid #eee;">{schedule_data.get('preferred_contact', 'whatsapp').upper()}</td></tr>
                    <tr><td style="padding: 8px; border-bottom: 1px solid #eee;"><strong>Dado de Contato:</strong></td><td style="padding: 8px; border-bottom: 1px solid #eee;">{schedule_data.get('phone') if schedule_data.get('preferred_contact') == 'whatsapp' else schedule_data.get('email')}</td></tr>
                    <tr><td style="padding: 8px; border-bottom: 1px solid #eee;"><strong>Placa do Veículo:</strong></td><td style="padding: 8px; border-bottom: 1px solid #eee;">{schedule_data['truck_plate']}</td></tr>
                    <tr><td style="padding: 8px; border-bottom: 1px solid #eee;"><strong>Peso da Carga:</strong></td><td style="padding: 8px; border-bottom: 1px solid #eee;">{schedule_data['cargo_weight']} kg</td></tr>
                    <tr><td style="padding: 8px; border-bottom: 1px solid #eee;"><strong>Tipo de Armazenamento:</strong></td><td style="padding: 8px; border-bottom: 1px solid #eee;">{schedule_data['storage_type']}</td></tr>
                    <tr><td style="padding: 8px; border-bottom: 1px solid #eee;"><strong>Tipo da Carga:</strong></td><td style="padding: 8px; border-bottom: 1px solid #eee;">{schedule_data['cargo_type']} ({schedule_data['pallet_quantity']} Qtd.)</td></tr>
                    <tr><td style="padding: 8px; border-bottom: 1px solid #eee;"><strong>Data Prevista:</strong></td><td style="padding: 8px; border-bottom: 1px solid #eee;">{schedule_data['schedule_date']}</td></tr>
                    <tr><td style="padding: 8px;"><strong>Pré-Senha:</strong></td><td style="padding: 8px;"><strong style="color: #137333;">{schedule_data['access_code']}</strong></td></tr>
                </table>

                <div style="text-align: center; margin-top: 25px;">
                    <a href="{APP_URL}/agendamentos" style="background-color: #0b192c; color: #ffc107; padding: 12px 24px; text-decoration: none; font-weight: bold; border-radius: 6px; display: inline-block;">
                        👉 Acessar Painel para Aprovar ou Recusar
                    </a>
                </div>
            </div>
        </body>
        </html>
        """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = SMTP_EMAIL
    msg["To"] = NOTIFY_EMAIL
    msg.attach(MIMEText(body_html, "html"))

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=15) as server:
      server.starttls()
      server.login(SMTP_EMAIL, SMTP_PASSWORD)
      server.sendmail(SMTP_EMAIL, NOTIFY_EMAIL, msg.as_string())

    print("E-mail de notificação enviado com sucesso!")
  except Exception as e:
    print(f"Erro ao enviar e-mail de notificação: {e}")


def init_db():
  if not DATABASE_URL:
    return
  conn = None
  cur = None
  try:
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
            CREATE TABLE IF NOT EXISTS schedules (
                id SERIAL PRIMARY KEY,
                supplier_name VARCHAR(100) NOT NULL,
                truck_plate VARCHAR(20) NOT NULL,
                cargo_weight NUMERIC(10, 2) NOT NULL,
                storage_type VARCHAR(20) NOT NULL,
                dock_id INT NOT NULL DEFAULT 10,
                schedule_date DATE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            
            ALTER TABLE schedules ADD COLUMN IF NOT EXISTS cargo_type VARCHAR(20);
            ALTER TABLE schedules ADD COLUMN IF NOT EXISTS pallet_quantity INT DEFAULT 1;
            ALTER TABLE schedules ADD COLUMN IF NOT EXISTS access_code VARCHAR(20);
            ALTER TABLE schedules ADD COLUMN IF NOT EXISTS status VARCHAR(20) DEFAULT 'Pendente';
            ALTER TABLE schedules ADD COLUMN IF NOT EXISTS phone VARCHAR(30);
            ALTER TABLE schedules ADD COLUMN IF NOT EXISTS email VARCHAR(100);
            ALTER TABLE schedules ADD COLUMN IF NOT EXISTS preferred_contact VARCHAR(20) DEFAULT 'whatsapp';
            ALTER TABLE schedules ADD COLUMN IF NOT EXISTS invoice_number VARCHAR(100);
            ALTER TABLE schedules ADD COLUMN IF NOT EXISTS schedule_date DATE;
            
            ALTER TABLE schedules ALTER COLUMN schedule_time DROP NOT NULL;
            """
    )
    conn.commit()
    print("Banco de dados inicializado/atualizado com sucesso!")
  except Exception as e:
    print("Erro ao inicializar o banco:", e)
  finally:
    close_db_resources(cur, conn)


init_db()


class ScheduleRequest(BaseModel):
  supplier_name: str
  invoice_number: str = ""
  preferred_contact: str = "whatsapp"
  phone: str = ""
  email: str = ""
  truck_plate: str
  cargo_weight: float
  storage_type: str
  cargo_type: str
  pallet_quantity: int
  dock_id: int = 10
  schedule_date: str
  access_code: str


class StatusUpdateRequest(BaseModel):
  status: str


# --- DOWNLOAD DO MANUAL EM PDF (PÚBLICO) ---
@app.get("/manual.pdf")
def get_manual():
  pdf_path = "manual.pdf"
  if os.path.exists(pdf_path):
    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename="Manual_do_Fornecedor_Diniz.pdf",
    )
  elif os.path.exists(
      "Manual do Fornecedor Diniz Foods - Versão Corrigida.pdf"
  ):
    return FileResponse(
        "Manual do Fornecedor Diniz Foods - Versão Corrigida.pdf",
        media_type="application/pdf",
        filename="Manual_do_Fornecedor_Diniz.pdf",
    )
  else:
    raise HTTPException(
        status_code=404, detail="Manual em PDF não encontrado no servidor."
    )


# --- ROTA PARA EXPORTAR PDF NO BACKEND (COM FILTRO DE DATA OPCIONAL) ---
@app.get("/api/exportar-pdf")
def export_schedules_pdf(
    date: str = None, username: str = Depends(get_current_username)
):
  conn = None
  cur = None
  try:
    conn = get_db_connection()
    cur = conn.cursor()

    if date:
      cur.execute(
          """
              SELECT id, supplier_name, truck_plate, cargo_weight, storage_type, 
                     cargo_type, pallet_quantity, TO_CHAR(schedule_date, 'YYYY-MM-DD'), 
                     access_code, status, invoice_number
              FROM schedules
              WHERE schedule_date = %s
              ORDER BY supplier_name ASC;
              """,
          (date,),
      )
    else:
      cur.execute(
          """
              SELECT id, supplier_name, truck_plate, cargo_weight, storage_type, 
                     cargo_type, pallet_quantity, TO_CHAR(schedule_date, 'YYYY-MM-DD'), 
                     access_code, status, invoice_number
              FROM schedules
              ORDER BY supplier_name ASC;
              """
      )

    rows = cur.fetchall()

    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=landscape(letter))
    width, height = landscape(letter)

    c.setFont("Helvetica-Bold", 14)
    c.drawString(30, height - 30, "DINIZ FOODS - Relatório de Agendamentos")
    c.setFont("Helvetica", 9)

    if date:
      subtitle = (
          f"Com a Diniz você faz mais! | Agendamentos do dia: {date} (Ordenado"
          " A-Z)"
      )
    else:
      subtitle = (
          "Com a Diniz você faz mais! | Listagem Geral de Todos os Dias"
          " (Ordenado A-Z)"
      )

    c.drawString(30, height - 45, subtitle)

    y = height - 70
    c.setFont("Helvetica-Bold", 8)
    c.drawString(30, y, "Senha")
    c.drawString(75, y, "Status")
    c.drawString(130, y, "Fornecedor")
    c.drawString(310, y, "Nota(s) Fiscal(is)")
    c.drawString(390, y, "Placa")
    c.drawString(440, y, "Peso (kg)")
    c.drawString(500, y, "Armaz.")
    c.drawString(560, y, "Tipo Carga")
    c.drawString(640, y, "Qtd")
    c.drawString(690, y, "Data Chegada")

    c.line(30, y - 4, width - 30, y - 4)
    y -= 18

    c.setFont("Helvetica", 8)
    for r in rows:
      if y < 35:
        c.showPage()
        y = height - 40
        c.setFont("Helvetica", 8)

      c.drawString(30, y, str(r[8] or "-"))
      c.drawString(75, y, str(r[9] or "Pendente"))
      c.drawString(130, y, str(r[1] or "")[:32])
      c.drawString(310, y, str(r[10] or "-"))
      c.drawString(390, y, str(r[2] or "-"))
      c.drawString(440, y, str(r[3] or "-"))
      c.drawString(500, y, str(r[4] or "-"))
      c.drawString(560, y, str(r[5] or "-"))
      c.drawString(640, y, str(r[6] or "-"))
      c.drawString(690, y, str(r[7] or "-"))

      y -= 14

    c.save()
    buffer.seek(0)

    filename = (
        f"agendamentos_{date}.pdf"
        if date
        else "relatorio_geral_agendamentos.pdf"
    )

    return Response(
        content=buffer.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
  except Exception as e:
    raise HTTPException(
        status_code=500, detail=f"Erro ao gerar relatório em PDF: {str(e)}"
    )
  finally:
    close_db_resources(cur, conn)


# --- TELA DE FORMULÁRIO DO SOLICITANTE (PÚBLICO) ---
@app.get("/", response_class=HTMLResponse)
def get_form():
  return """
    <!DOCTYPE html>
    <html lang="pt-BR">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Diniz Alimentos - Agendamento de Carga</title>
        <link href="https://fonts.googleapis.com/css2?family=Poppins:wght@400;600;700&display=swap" rel="stylesheet">
        <style>
            * { box-sizing: border-box; }
            body { 
                font-family: 'Poppins', sans-serif; 
                background: linear-gradient(135deg, #0b192c 0%, #1e3e62 100%); 
                min-height: 100vh;
                margin: 0; 
                padding: 20px 10px; 
                display: flex; 
                justify-content: center; 
                align-items: center; 
            }
            .card { 
                background: #ffffff; 
                border-radius: 12px; 
                box-shadow: 0 10px 30px rgba(0,0,0,0.3); 
                width: 100%; 
                max-width: 700px; 
                overflow: hidden;
            }
            .header-banner {
                background: linear-gradient(90deg, #0b192c 0%, #1e3e62 100%);
                padding: 30px 20px;
                text-align: center;
                border-bottom: 4px solid #ffc107;
                color: white;
            }
            .brand-title { font-size: 34px; font-weight: 700; letter-spacing: 1px; margin: 0; color: #ffffff; }
            .brand-title span { color: #ffc107; }
            .slogan { font-size: 17px; color: #ffc107; font-weight: 600; margin-top: 6px; letter-spacing: 0.5px; }
            
            .info-box {
                background-color: #fff9e6;
                border-left: 6px solid #ffc107;
                padding: 20px 25px;
                margin: 25px 35px 0 35px;
                border-radius: 6px;
            }
            .info-box-title {
                font-weight: 700;
                color: #0b192c;
                font-size: 18px;
                margin-bottom: 10px;
                display: flex;
                align-items: center;
                gap: 6px;
            }
            .info-box-text { font-size: 16px; color: #444; line-height: 1.5; margin-bottom: 12px; }
            .info-box-time {
                font-weight: 700;
                color: #b78103;
                background: #fff0c2;
                padding: 8px 12px;
                border-radius: 4px;
                display: inline-block;
                margin-bottom: 10px;
                font-size: 16px;
            }
            .info-box-alert {
                font-weight: 700;
                color: #0b192c;
                background: #ffe89c;
                padding: 10px 14px;
                border-radius: 4px;
                display: block;
                margin-bottom: 12px;
                font-size: 16px;
            }
            .btn-manual {
                display: inline-block;
                width: 100%;
                text-align: center;
                background-color: #0b192c;
                color: #ffc107;
                padding: 14px;
                border-radius: 6px;
                font-size: 17px;
                font-weight: 700;
                text-decoration: none;
                transition: background 0.2s;
            }
            .btn-manual:hover { background-color: #1e3e62; }

            .form-body { padding: 30px 35px 35px 35px; }
            
            .form-group { margin-bottom: 22px; }
            label { display: block; margin-bottom: 8px; font-weight: 700; color: #0b192c; font-size: 17px; }
            input, select { 
                width: 100%; 
                padding: 16px 18px; 
                border: 2px solid #dcdfe6; 
                border-radius: 8px; 
                font-size: 18px;
                font-family: inherit;
                transition: border-color 0.2s;
            }
            input:focus, select:focus { outline: none; border-color: #0b192c; }
            .uppercase-input { text-transform: uppercase; }
            
            button.btn-submit { 
                width: 100%; 
                padding: 18px; 
                background: linear-gradient(90deg, #ffc107 0%, #e0a800 100%); 
                color: #0b192c; 
                border: none; 
                border-radius: 8px; 
                font-size: 20px; 
                cursor: pointer; 
                font-weight: 700; 
                text-transform: uppercase;
                letter-spacing: 0.5px;
                margin-top: 15px;
                box-shadow: 0 4px 12px rgba(255, 193, 7, 0.3);
                transition: transform 0.1s, box-shadow 0.2s;
            }
            button.btn-submit:hover { 
                background: linear-gradient(90deg, #e0a800 100%, #c69500 100%); 
                transform: translateY(-1px);
            }
            .message { 
                margin-top: 20px; 
                padding: 16px; 
                border-radius: 8px; 
                display: none; 
                text-align: center; 
                font-size: 18px; 
                line-height: 1.5; 
            }
            .success { background-color: #e6f4ea; color: #137333; border: 1px solid #ceead6; }
            .error { background-color: #fce8e6; color: #c5221f; border: 1px solid #fad2cf; }
        </style>
    </head>
    <body>
        <div class="card">
            <div class="header-banner">
                <div class="brand-title">DINIZ <span>FOODS</span></div>
                <div class="slogan">COM A DINIZ VOCÊ FAZ MAIS!</div>
            </div>

            <div class="info-box">
                <div class="info-box-title">📌 Informações Importantes</div>
                <div class="info-box-time">⏰ Recebimento: Das 07:30 às 12:00</div>
                <div class="info-box-alert">📄 Entregar nota fiscal ao lado da doca 10</div>
                <div class="info-box-text">
                    Todas as normas operacionais, regras de conduta, EPIs e padrões de carga estão detalhados no nosso manual oficial.
                </div>
                <a href="/manual.pdf" target="_blank" class="btn-manual">📖 Visualizar Manual do Fornecedor (PDF)</a>
            </div>
            
            <div class="form-body">
                <form id="scheduleForm">
                    <div class="form-group">
                        <label for="supplier">NOME DO FORNECEDOR:</label>
                        <input type="text" id="supplier" class="uppercase-input" required placeholder="Ex: SILVA ALIMENTOS LTDA">
                    </div>

                    <div class="form-group">
                        <label for="invoiceNumber">NÚMERO DA(S) NOTA(S) FISCAL(IS):</label>
                        <input type="text" id="invoiceNumber" class="uppercase-input" required placeholder="Ex: 1234 / 1235 ou 000.123">
                    </div>

                    <div class="form-group">
                        <label for="preferredContact">RECEBER CONFIRMAÇÃO POR:</label>
                        <select id="preferredContact" onchange="toggleContactInput()" required>
                            <option value="whatsapp" selected>📱 WhatsApp</option>
                            <option value="email">✉️ E-mail</option>
                        </select>
                    </div>

                    <div class="form-group" id="phoneGroup">
                        <label for="phone">CELULAR / WHATSAPP:</label>
                        <input type="text" id="phone" required placeholder="Ex: 11999998888 (com DDD)">
                    </div>

                    <div class="form-group" id="emailGroup" style="display: none;">
                        <label for="email">E-MAIL DE CONTATO:</label>
                        <input type="email" id="email" placeholder="Ex: contato@fornecedor.com">
                    </div>

                    <div class="form-group">
                        <label for="plate">PLACA DO VEÍCULO:</label>
                        <input type="text" id="plate" class="uppercase-input" required placeholder="Ex: ABC1D23">
                    </div>

                    <div class="form-group">
                        <label for="weight">PESO DA CARGA (KG):</label>
                        <input type="number" step="0.1" id="weight" required placeholder="Ex: 1500.50">
                    </div>

                    <div class="form-group">
                        <label for="storage">TIPO DE ARMAZENAMENTO:</label>
                        <select id="storage" required>
                            <option value="Seco">Seco</option>
                            <option value="Resfriado">Resfriado</option>
                            <option value="Congelado">Congelado</option>
                        </select>
                    </div>

                    <div class="form-group">
                        <label for="cargoType">TIPO DA CARGA:</label>
                        <select id="cargoType" required onchange="toggleQuantityInput()">
                            <option value="Paletizada">Paletizada</option>
                            <option value="Batida">Batida (Carga Solta)</option>
                        </select>
                    </div>

                    <div class="form-group" id="qtyGroup">
                        <label for="qtyLabel" id="qtyLabel">QUANTIDADE DE PALETES:</label>
                        <input type="number" id="qtyInput" min="1" required placeholder="Ex: 26">
                    </div>

                    <div class="form-group">
                        <label for="scheduleDate">DATA DA CHEGADA:</label>
                        <input type="date" id="scheduleDate" required>
                    </div>

                    <button type="submit" class="btn-submit">Solicitar Agendamento</button>
                </form>
                <div id="responseMsg" class="message"></div>
            </div>
        </div>

        <script>
            function generateRandomCode() {
                const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789';
                let code = '';
                for
