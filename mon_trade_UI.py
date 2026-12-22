import json
import streamlit as st
import math
import trade_builder as tb
import random
import pico_link

with open ('species.json', 'r', encoding = 'utf-8') as f:
      species_to_id=json.load(f)
with open ('type.json', 'r', encoding = 'utf-8') as f:
      type_to_index=json.load(f)      
with open ('species_to_cr_type_growth_base_stats.json','r', encoding='utf-8') as f:
    base_stat=json.load(f)
with open('moves_with_pp.json','r', encoding = 'utf-8') as f:
    moves_with_pp=json.load(f)
with open ('char_byte.json', 'r', encoding = 'utf-8') as f:
      gen1_byte_to_char=json.load(f)

#convert byte (string) to byte (integer)
gen1_byte_to_char_int = {int(byte):char for byte,char in gen1_byte_to_char.items()}
#reverse dictionary (character to integer)
gen1_char_to_byte = {char:byte for byte, char in gen1_byte_to_char_int.items()}

species_to_cr_typeindex_growth_stats={species: [cr,type_to_index[type1],type_to_index[type2],growth,stats]
    for species, [cr,type1,type2,growth,stats] in base_stat.items()}

#live view of what the Pico and the Game Boy are doing
@st.fragment(run_every=2)
def show_pico():
     try:
          loaded, trades, message = pico_link.status()
          st.info(f'Pico: {message}. Trades so far: {trades}.')
     except (ConnectionError, ValueError) as e:
          st.warning(f'Pico: {e}')
show_pico()

species = st.sidebar.selectbox(
     'Pokemon: Type to Search', options=species_to_id.keys())
level = st.sidebar.number_input(
     'Level', max_value=100, min_value=5)
OT_ID = st.sidebar.number_input(
     'Trainer ID.', max_value=65535)
OT_NAME_INPUT=st.sidebar.text_input(
     'Trainer Name', value="")
move1 = st.sidebar.selectbox(
     'Move 1: Type to Search', options=moves_with_pp.keys())
move2 = st.sidebar.selectbox(
     'Move 2: Type to Search', options=moves_with_pp.keys())
move3 = st.sidebar.selectbox(
     'Move 3: Type to Search', options=moves_with_pp.keys())
move4 = st.sidebar.selectbox(
     'Move 4: Type to Search', options=moves_with_pp.keys())

DV_input=st.sidebar.selectbox(
     'DVs', options=['Random','Max','Shiny','Custom']
)
if DV_input=='Random':
     ATK_DV=random.randint(0,15)
     DEF_DV=random.randint(0,15)
     SPD_DV=random.randint(0,15)
     SPE_DV=random.randint(0,15)
 
elif DV_input=='Max':
     ATK_DV=15
     DEF_DV=15
     SPD_DV=15
     SPE_DV=15
elif DV_input=='Shiny':
     ATK_DV=15
     DEF_DV=10
     SPD_DV=10
     SPE_DV=10
elif DV_input=='Custom':
     ATK_DV=st.sidebar.number_input(
     'Attack DV', max_value=15, min_value=0)
     DEF_DV=st.sidebar.number_input(
     'Defense DV', max_value=15, min_value=0)
     SPD_DV=st.sidebar.number_input(
     'Speed DV', max_value=15, min_value=0)
     SPE_DV=st.sidebar.number_input(
     'Special DV', max_value=15, min_value=0)

EV_input=st.sidebar.selectbox(
     'EV Training', options=['No Training','Lightly Trained','Moderately Trained','Heavily Trained', 'Maxed']
)
if EV_input=='No Training':
     HP_EV=0
     ATK_EV=0
     DEF_EV=0
     SPD_EV=0
     SPE_EV=0
elif EV_input=='Lightly Trained':
     HP_EV=5000
     ATK_EV=5000
     DEF_EV=5000
     SPD_EV=5000
     SPE_EV=5000
elif EV_input=='Moderately Trained':
     HP_EV=25000
     ATK_EV=25000
     DEF_EV=25000
     SPD_EV=25000
     SPE_EV=25000
elif EV_input=='Heavily Trained':
     HP_EV=50000
     ATK_EV=50000
     DEF_EV=50000
     SPD_EV=50000
     SPE_EV=50000
elif EV_input=='Maxed':
     HP_EV=65535
     ATK_EV=65535
     DEF_EV=65535
     SPD_EV=65535
     SPE_EV=65535

if st.sidebar.button("Generate Pokemon for Trade"):
     mon_nickname=tb.get_mon_nickname (species, gen1_char_to_byte)
     OT_name=tb.get_TRAINER_name (OT_NAME_INPUT, gen1_char_to_byte)
     mon_block=tb.generate_mon_block (base_stat, species_to_id,species_to_cr_typeindex_growth_stats,
                        moves_with_pp,
                        species, 
                        move1, move2, move3, move4,
                        OT_ID,
                        HP_EV, ATK_EV, DEF_EV, SPD_EV,SPE_EV,
                        ATK_DV, DEF_DV, SPD_DV, SPE_DV,
                        level,
                        )
     trade_block=tb.generate_trade_block (species,species_to_id, mon_block, OT_name, mon_nickname)
     try:
          pico_link.send(trade_block, OT_name)
          st.success(f'{species} is on the Pico. On the Game Boy, talk to the Cable Club attendant and choose TRADE CENTER.')
     except (ConnectionError, ValueError) as e:
          st.error(f'{species} was not sent to the Pico: {e}')
     for h in trade_block[0:404]:
          st.write(hex(h))

   