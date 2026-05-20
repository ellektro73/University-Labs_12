"""
Програма для аналізу рівня народжуваності серед підлітків
з використанням бібліотек pandas та Bokeh.
"""

import pandas as pd
import numpy as np
from bokeh.plotting import figure, show, output_file
from bokeh.models import HoverTool, ColumnDataSource, FactorRange
from bokeh.layouts import row
import os
from datetime import datetime


# ========== ТРАНСФОРМАЦІЯ ДАНИХ З ФОРМАТУ WORLD BANK ==========

def transform_worldbank_data(df_raw):
    """
    Перетворює дані з формату Світового банку (країни в рядках, роки в колонках)
    у формат, зручний для аналізу (стовпці: Year, Ukraine, Estonia).
    """
    df_clean = df_raw.dropna(subset=['Country Name'], how='all')

    df_countries = df_clean[df_clean['Country Name'].isin(['Ukraine', 'Estonia'])].copy()

    year_cols = [col for col in df_countries.columns if '[YR' in col]

    # Збираємо дані у довгий формат
    records = []
    for _, row in df_countries.iterrows():
        country = row['Country Name']
        for col in year_cols:
            year = int(col.split('[')[0].strip())
            value = row[col]
            if pd.notna(value):  # Ігноруємо пропуски
                records.append({'Year': year, 'Country': country, 'Value': value})

    df_long = pd.DataFrame(records)

    df_pivot = df_long.pivot(index='Year', columns='Country', values='Value').reset_index()

    df_pivot.columns.name = None
    df_result = df_pivot.rename(columns={'Ukraine': 'Ukraine', 'Estonia': 'Estonia'})

    df_result = df_result.sort_values('Year').reset_index(drop=True)

    return df_result


# ========== ЗАВАНТАЖЕННЯ ТА ПІДГОТОВКА ДАНИХ ==========

def load_data(filename):
    """
    Завантаження даних із CSV-файлу (підтримує як простий, так і формат World Bank).
    """
    try:
        if not os.path.exists(filename):
            raise FileNotFoundError(f"Файл {filename} не знайдено.")

        df_raw = pd.read_csv(filename, encoding='utf-8')

        if 'Country Name' in df_raw.columns and 'Series Name' in df_raw.columns:
            print("[✓] Виявлено формат World Bank. Виконується трансформація...")
            df = transform_worldbank_data(df_raw)
            print("[✓] Трансформацію завершено.")
        else:
            required_cols = ['Year', 'Ukraine', 'Estonia']
            for col in required_cols:
                if col not in df_raw.columns:
                    raise ValueError(f"У файлі відсутня необхідна колонка: {col}")

            df = df_raw[required_cols].copy()
            df['Year'] = df['Year'].astype(int)
            df['Ukraine'] = df['Ukraine'].astype(float)
            df['Estonia'] = df['Estonia'].astype(float)

        # Видаляємо рядки з пропусками
        df = df.dropna()

        # Перевірка, чи є дані після очищення
        if df.empty:
            print("[!] Помилка: Файл не містить жодних коректних даних!")
            return None

        return df

    except Exception as e:
        print(f"Помилка завантаження даних: {e}")
        return None


def prepare_data(df):
    """
    Додаткові розрахунки: середнє, різниця, темп змін.
    """
    df = df.copy()
    df['Difference'] = df['Ukraine'] - df['Estonia']
    df['Ukraine_pct_change'] = df['Ukraine'].pct_change() * 100
    df['Estonia_pct_change'] = df['Estonia'].pct_change() * 100
    return df


# ========== СТАТИСТИЧНИЙ АНАЛІЗ ==========

def compute_statistics(df):
    """
    Обчислення статистичних показників для кожної країни.
    """
    stats = {}
    for country in ['Ukraine', 'Estonia']:
        stats[country] = {
            'max': df[country].max(),
            'min': df[country].min(),
            'mean': df[country].mean(),
            'std': df[country].std(),
            'year_max': df.loc[df[country].idxmax(), 'Year'],
            'year_min': df.loc[df[country].idxmin(), 'Year']
        }
    return stats


# ========== ІНТЕРАКТИВНА ВІЗУАЛІЗАЦІЯ (BOKEH) ==========

def create_interactive_line_chart(df):
    """
    Інтерактивний лінійний графік для обох країн.
    """
    source = ColumnDataSource(df)

    p = figure(
        title="Рівень народжуваності підлітків",
        x_axis_label="Рік",
        y_axis_label="Пологів на 1000 жінок 15-19 років",
        width=800,
        height=500,
        tools="pan,box_zoom,wheel_zoom,reset,save"
    )

    p.line('Year', 'Ukraine', source=source,
           line_width=3, color='purple', legend_label='Україна')
    p.line('Year', 'Estonia', source=source,
           line_width=3, color='orange', legend_label='Естонія')

    # Маркери
    p.circle('Year', 'Ukraine', source=source, size=6, color='purple')
    p.square('Year', 'Estonia', source=source, size=6, color='orange')

    hover = HoverTool()
    hover.tooltips = [
        ("Рік", "@Year"),
        ("Україна", "@Ukraine{0.00}"),
        ("Естонія", "@Estonia{0.00}"),
        ("Різниця", "@Difference{0.00}")
    ]
    p.add_tools(hover)

    p.legend.location = "top_right"
    p.grid.grid_line_alpha = 0.3

    return p


def create_interactive_bar_chart(df, country):
    """
    Стовпчаста діаграма для однієї країни.
    """
    country_name = 'Україна' if country == 'Ukraine' else 'Естонія'
    color = 'purple' if country == 'Ukraine' else 'orange'

    source = ColumnDataSource(df)

    p = figure(
        title=f"Динаміка народжуваності — {country_name}",
        x_axis_label="Рік",
        y_axis_label="Пологів на 1000 жінок",
        width=800,
        height=500,
    )

    p.vbar(x='Year', top=country, width=0.8, source=source,
           color=color, legend_label=country_name)

    hover = HoverTool(tooltips=[("Рік", "@Year"), ("Значення", f"@{country}{{0.00}}")])
    p.add_tools(hover)

    p.xgrid.grid_line_color = None
    p.legend.location = "top_right"

    return p


def create_comparison_chart(df):
    """
    Порівняльний графік на одній панелі з використанням FactorRange.
    Цей метод працює без dodge і гарантовано відображає два ряди стовпців.
    """
    # Підготовка даних для згрупованих стовпців
    years = df['Year'].astype(str).tolist()

    # Створюємо список пар для групування
    x = []
    values = []
    colors = []

    for year in years:
        # Дані для України
        ukraine_val = df[df['Year'] == int(year)]['Ukraine'].values[0]
        x.append((year, 'Україна'))
        values.append(ukraine_val)
        colors.append('purple')

        # Дані для Естонії
        estonia_val = df[df['Year'] == int(year)]['Estonia'].values[0]
        x.append((year, 'Естонія'))
        values.append(estonia_val)
        colors.append('orange')

    source = ColumnDataSource(data=dict(x=x, values=values, colors=colors))

    p = figure(
        title="Порівняння народжуваності: Україна vs Естонія",
        x_range=FactorRange(*x),
        width=1000,
        height=500,
        toolbar_location="above",
        tools="pan,box_zoom,wheel_zoom,reset,save"
    )

    # Стовпці
    p.vbar(x='x', top='values', width=0.8, source=source,
           color='colors', alpha=0.8)

    p.xaxis.major_label_orientation = 45
    p.xgrid.grid_line_color = None
    p.yaxis.axis_label = "Пологів на 1000 жінок"
    p.xaxis.axis_label = "Рік"

    hover = HoverTool(tooltips=[
        ("Рік-країна", "@x"),
        ("Значення", "@values{0.00}")
    ])
    p.add_tools(hover)

    return p


def save_plot(plot, filename):
    """
    Збереження інтерактивного графіка у HTML-файл.
    """
    try:
        output_file(filename)
        show(plot)
        print(f"[✓] Графік збережено у {filename}")
    except Exception as e:
        print(f"[!] Помилка збереження: {e}")


# ========== ЗБЕРЕЖЕННЯ РЕЗУЛЬТАТІВ ==========

def save_statistics_to_file(stats, filename="statistics_report.txt"):
    """
    Збереження статистики у текстовий файл.
    """
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            f.write("=" * 60 + "\n")
            f.write("ЗВІТ ПРО СТАТИСТИКУ НАРОДЖУВАНОСТІ\n")
            f.write(f"Дата: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("=" * 60 + "\n\n")

            for country, values in stats.items():
                country_ua = "Україна" if country == "Ukraine" else "Естонія"
                f.write(f"Країна: {country_ua}\n")
                f.write(f"  Максимум: {values['max']:.2f} ({values['year_max']})\n")
                f.write(f"  Мінімум: {values['min']:.2f} ({values['year_min']})\n")
                f.write(f"  Середнє: {values['mean']:.2f}\n")
                f.write(f"  Стандартне відхилення: {values['std']:.2f}\n\n")

            f.write("=" * 60 + "\n")
        print(f"[✓] Статистику збережено у файл: {filename}")
    except Exception as e:
        print(f"[!] Помилка збереження статистики: {e}")


def save_to_excel(df, filename="statistics_report.xlsx"):
    """
    Збереження даних у Excel форматі.
    """
    try:
        # Перевіряємо чи встановлено openpyxl
        try:
            import openpyxl
        except ImportError:
            print("[!] Для збереження Excel встановіть: pip install openpyxl")
            return

        df_to_save = df.copy()

        # Округлюємо числові колонки
        for col in df_to_save.columns:
            if df_to_save[col].dtype in ['float64', 'float32']:
                df_to_save[col] = df_to_save[col].round(2)

        df_to_save = df_to_save.sort_values('Year')
        df_to_save = df_to_save.fillna('-')

        # Зберігаємо у Excel
        df_to_save.to_excel(filename, index=False, sheet_name='Дані')

        print(f"[✓] Excel файл збережено у {filename}")

    except Exception as e:
        print(f"[!] Помилка: {e}")


# ========== ОСНОВНА ПРОГРАМА З ДІАЛОГОМ ==========

def main():
    print("\n" + "=" * 60)
    print("📊 ПРОГРАМА АНАЛІЗУ НАРОДЖУВАНОСТІ ПІДЛІТКІВ")
    print("=" * 60)

    # ---- Завантаження даних ----
    filename = input("Введіть назву CSV-файлу або натисніть Enter: ").strip()
    if not filename:
        filename = "adolescent_fertility.csv"

    df_raw = load_data(filename)
    if df_raw is None:
        print("[!] Неможливо продовжити роботу. Перевірте файл даних.")
        return

    print(f"\n[✓] Завантажено дані за {len(df_raw)} років: {df_raw['Year'].min()} - {df_raw['Year'].max()}")

    # ---- Підготовка даних ----
    print("[1] Підготовка даних...")
    df = prepare_data(df_raw)
    stats = compute_statistics(df)

    # ---- Виведення статистики в консоль ----
    print("\n📈 СТАТИСТИЧНІ ПОКАЗНИКИ:")
    for country, s in stats.items():
        country_ua = "Україна" if country == "Ukraine" else "Естонія"
        print(f"\n{country_ua}:")
        print(f"  Максимум: {s['max']:.2f} ({s['year_max']})")
        print(f"  Мінімум: {s['min']:.2f} ({s['year_min']})")
        print(f"  Середнє: {s['mean']:.2f}")
        reduction = ((s['max'] - s['min']) / s['max'] * 100) if s['max'] > 0 else 0
        print(f"  Зниження: {reduction:.1f}%")

    # ---- Збереження результатів ----
    save_statistics_to_file(stats)
    save_to_excel(df)

    # ---- Інтерактивне меню ----
    while True:
        print("\n" + "=" * 60)
        print("ОБЕРІТЬ ДІЮ:")
        print("1 - Лінійний графік (обидві країни)")
        print("2 - Стовпчаста діаграма (Україна)")
        print("3 - Стовпчаста діаграма (Естонія)")
        print("4 - Порівняльний графік (стовпці поруч)")
        print("5 - Зберегти всі графіки у HTML")
        print("6 - Вийти з програми")
        print("=" * 60)

        choice = input("Ваш вибір: ").strip()

        try:
            if choice == '1':
                p = create_interactive_line_chart(df)
                show(p)

            elif choice == '2':
                p = create_interactive_bar_chart(df, 'Ukraine')
                show(p)

            elif choice == '3':
                p = create_interactive_bar_chart(df, 'Estonia')
                show(p)

            elif choice == '4':
                p = create_comparison_chart(df)
                show(p)

            elif choice == '5':
                print("\n[*] Збереження графіків...")
                save_plot(create_interactive_line_chart(df), "line_chart.html")
                save_plot(create_interactive_bar_chart(df, 'Ukraine'), "ukraine_bar.html")
                save_plot(create_interactive_bar_chart(df, 'Estonia'), "estonia_bar.html")
                save_plot(create_comparison_chart(df), "comparison.html")
                print("[✓] Усі графіки збережено у HTML-файли.")

            elif choice == '6':
                print("\nДо побачення!")
                break

            else:
                print("[!] Невірний вибір. Спробуйте ще раз.")

        except Exception as e:
            print(f"[!] Помилка під час побудови графіка: {e}")


if __name__ == "__main__":
    main()