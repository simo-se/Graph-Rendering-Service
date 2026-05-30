import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from io import BytesIO

def generate_chart_image(brand, model, data):
    # Stile grafico
    plt.style.use('ggplot')
    fig, ax = plt.subplots(figsize=(10, 6))

    dates = [row['REFERENCE_DATE'] for row in data]
    a_plus = [row['PRICE_A_PLUS'] for row in data]
    ab = [row['PRICE_AB'] for row in data]
    b_plus = [row['PRICE_B_PLUS'] for row in data]

    # Plot delle tre curve
    ax.plot(dates, a_plus, label='Max (A+)', color='#e74c3c', linewidth=2)
    ax.plot(dates, ab, label='Medio (AB)', color='#f1c40f', linewidth=2)
    ax.plot(dates, b_plus, label='Min (B+)', color='#2ecc71', linewidth=2)

    # Area di variazione prezzi
    ax.fill_between(dates, b_plus, a_plus, color='gray', alpha=0.1)

    # Formato data asse X
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m'))
    fig.autofmt_xdate()

    ax.set_title(f"Price History: {brand} {model}", fontsize=14, pad=20)
    ax.legend()
    
    # Watermark di sicurezza
    fig.text(0.9, 0.02, 'SaaS Pricing Data - Confidential', 
             fontsize=10, color='gray', ha='right', va='bottom', alpha=0.4)

    # Salva in memoria
    buf = BytesIO()
    plt.savefig(buf, format='png', dpi=120, bbox_inches='tight')
    plt.close(fig)
    buf.seek(0)
    return buf.getvalue()
