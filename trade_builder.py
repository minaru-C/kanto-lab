import math

  
def write_24bit(mon_block, value_to_bits, offset):
    
    mon_block[offset] = value_to_bits >> 16 
    mon_block[offset + 1]= (value_to_bits>>8) & 0xFF 
    mon_block[offset + 2]= value_to_bits & 0xFF 
    return mon_block

def write_16bit (mon_block, value_to_bits, offset):
    
    mon_block[offset] = value_to_bits >> 8 
    mon_block[offset + 1]= value_to_bits & 0xFF 
    return mon_block

def write_packed_nibbles_to_byte (mon_block, high,low, offset):
    
    mon_block[offset] = (high <<4)| low 
    return mon_block

#calculate experience from level and growth rate
def get_EXP (growth_rate, level):
     if growth_rate == "Medium Slow":
        EXP=int((6/5*level**3)-(15*level**2)+(100*level)-140)
     elif growth_rate == "Medium Fast":
        EXP=level**3
     elif growth_rate == "Slow":
        EXP=int(5/4*level**3)
     elif growth_rate == "Fast":
        EXP=int(4/5*level**3)
     else:
        raise ValueError(f"Unknown growth rate: {growth_rate}")
     if level==1:
        return 0
     return EXP

#stat experience counts through its square root, which the game rounds up
def get_EV_bonus (EV):
    root = math.isqrt(EV)
    if root * root < EV:
        root += 1
    return min(root, 255) // 4

def get_HP (mon_block,base, DV, EV, level):   
    HP_stat = (((base + DV) * 2 + get_EV_bonus(EV)) * level) // 100 + level + 10
    write_16bit(mon_block, HP_stat,1)
    write_16bit(mon_block,HP_stat,34)
    return HP_stat

def get_stat (mon_block,base, DV, EV, level, n):
    STAT = (((base + DV) * 2 + get_EV_bonus(EV)) * level) // 100 + 5
    write_16bit(mon_block, STAT, n)
    return STAT

def get_TRAINER_name (OT_NAME_INPUT, gen1_char_to_byte):
                               
    OT_NAME_INDEX=[]
    OT_name=bytearray(11)
    for name in OT_NAME_INPUT:
        OT_NAME_INDEX.append(gen1_char_to_byte[name])
    OT_name[0:11] = OT_NAME_INDEX + ((11-len(OT_NAME_INDEX)) * [0x50])
    
    return OT_name

def get_mon_nickname (species, gen1_char_to_byte):
    
    mon_charbyte = []
    mon_nickname=bytearray(11)
    for character in species.replace(". ", "."): #the game writes MR.MIME without a space
        mon_charbyte += [gen1_char_to_byte[character.upper()]] 
    mon_nickname[0:11] = mon_charbyte + ((11 - len(mon_charbyte)) * [0x50])

    return mon_nickname

def generate_mon_block (base_stat, species_to_id,species_to_cr_typeindex_growth_stats,
                        moves_with_pp,
                        species, 
                        move1, move2, move3, move4,
                        OT_ID,
                        HP_EV, ATK_EV, DEF_EV, SPD_EV,SPE_EV,
                        ATK_DV, DEF_DV, SPD_DV, SPE_DV,
                        level,
                        ):
    #empty byte array
    mon_block=bytearray(44)

    #active stats
    hp_base=base_stat[species][4]["HP"]
    attack_base=base_stat[species][4]["Attack"]
    defense_base=base_stat[species][4]["Defense"]
    speed_base=base_stat[species][4]["Speed"]
    special_base=base_stat[species][4]["Special"]
    HP_DV=(ATK_DV & 1)<<3 | (DEF_DV & 1)<<2 | (SPD_DV & 1) <<1 | (SPE_DV & 1)
    #experience
    growth_rate=species_to_cr_typeindex_growth_stats[species][3]
    EXP=get_EXP(growth_rate,level)

    mon_block[0]=species_to_id[species]
    mon_block[3]=level
    mon_block[4]=0x00
    mon_block[5]=species_to_cr_typeindex_growth_stats[species][1]
    mon_block[6]=species_to_cr_typeindex_growth_stats[species][2]
    mon_block[7]=species_to_cr_typeindex_growth_stats[species][0]
    mon_block[8]=moves_with_pp[move1]["id"]
    mon_block[9]=moves_with_pp[move2]["id"]
    mon_block[10]=moves_with_pp[move3]["id"]
    mon_block[11]=moves_with_pp[move4]["id"]
    write_16bit(mon_block, OT_ID,12)
    write_24bit(mon_block,EXP,14)
    write_16bit(mon_block,HP_EV,17)
    write_16bit(mon_block,ATK_EV,19)
    write_16bit(mon_block,DEF_EV,21)
    write_16bit(mon_block,SPD_EV,23)
    write_16bit(mon_block,SPE_EV,25)
    write_packed_nibbles_to_byte(mon_block,ATK_DV, DEF_DV, 27)
    write_packed_nibbles_to_byte(mon_block,SPD_DV, SPE_DV, 28)
    mon_block[29]=moves_with_pp[move1]["max_pp"]
    mon_block[30]=moves_with_pp[move2]["max_pp"]
    mon_block[31]=moves_with_pp[move3]["max_pp"]
    mon_block[32]=moves_with_pp[move4]["max_pp"]
    mon_block[33]=level
    get_HP(mon_block, hp_base,HP_DV,HP_EV,level)
    get_stat (mon_block,attack_base,ATK_DV,ATK_EV,level,36)
    get_stat (mon_block, defense_base,DEF_DV,DEF_EV,level,38)
    get_stat (mon_block,speed_base,SPD_DV,SPD_EV,level,40)
    get_stat (mon_block,special_base,SPE_DV,SPE_EV,level,42)
    
    return mon_block

def generate_trade_block (species,species_to_id, mon_block, OT_name, mon_nickname):
    trade_block=bytearray(404)
    #party count=1
    trade_block[0]=1
    #species index [list of one integer] + terminator bytes [list of 6] = list of 7 values
    trade_block[1:8]=[species_to_id[species]] + 6*[0xFF]#1-7
    trade_block[8:52]=mon_block
    trade_block[52:272]= (5*44) * [0x00]
    trade_block[272:283]= OT_name
    trade_block[283:338]= (5*11) * [0x50]
    trade_block[338:349]=mon_nickname
    trade_block[349:404]=(5*11)*[0x50]


    return trade_block