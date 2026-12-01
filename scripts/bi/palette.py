"""Norvane colour system - 'Plum & Sky' (light, modern; matched to the user's reference 'Connected Car Market Snapshot').
Single source of truth for Power BI (theme/report/measures), Tableau and the EDA figures."""
PLUM = "#351049"        # primary series, titles, headline numbers, highlight pills
SKY = "#5CCBF5"         # series 2
PALE_BLUE = "#BDEAFB"   # series 3
LAVENDER = "#D3A8EC"    # series 4
VIOLET = "#A751D9"      # series 5 / alert emphasis (replaces red)
TINT_LAVENDER = "#E4C9F3"
TINT_LILAC = "#F1E4F9"
TINT_SKY = "#EAF8FD"
PAGE_BG = "#F0F9FF"
CARD_BG = "#FFFFFF"
BORDER = "#E2E8F0"       # card borders, gridlines, dividers
TEXT = "#1E293B"         # body text
MUTED = "#64748B"        # axis / secondary labels
GREY_BAR = "#C7D0DA"     # non-highlighted bars
WHITE = "#FFFFFF"
RADIUS = 12

CATEGORICAL = [PLUM, SKY, PALE_BLUE, LAVENDER, VIOLET, TINT_LAVENDER, TINT_LILAC, TINT_SKY, MUTED, GREY_BAR]
SEQ_PLUM = [TINT_LILAC, VIOLET, PLUM]
SEQ_SKY = [TINT_SKY, SKY, PLUM]
