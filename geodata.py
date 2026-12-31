# -*- coding: utf-8 -*-
"""静态地理坐标表：国家中心点 + 常见城市大致坐标，零依赖、不联网。

用途：地图默认按国家中心打点；放大后若有城市坐标则细化到城市级。
坐标均为大致位置（城市中心/国家几何中心），非精确定位，仅供态势展示。
"""
import functools

# 国家中心点（经度, 纬度）——与 world.json 的 name 字段一致
COUNTRY = {
    "China": (104.2, 35.9), "United States": (-98.6, 39.8), "Russia": (96.0, 61.5),
    "Canada": (-106.3, 56.1), "Brazil": (-51.9, -14.2), "Germany": (10.4, 51.2),
    "United Kingdom": (-3.4, 55.4), "France": (2.2, 46.6), "Japan": (138.3, 36.2),
    "India": (78.9, 22.0), "South Korea": (127.9, 36.5), "Australia": (134.5, -25.3),
    "Italy": (12.6, 42.8), "Spain": (-3.7, 40.4), "Netherlands": (5.3, 52.1),
    "Turkey": (35.2, 39.0), "Iran": (53.7, 32.4), "Vietnam": (108.3, 14.1),
    "Thailand": (101.0, 15.9), "Singapore": (103.8, 1.35), "Malaysia": (101.9, 4.2),
    "Indonesia": (117.3, -2.5), "Philippines": (122.0, 12.9), "Pakistan": (69.3, 30.4),
    "Bangladesh": (90.3, 23.7), "Ukraine": (31.2, 49.0), "Poland": (19.1, 52.2),
    "Romania": (25.0, 45.9), "Sweden": (15.0, 62.0), "Norway": (9.5, 61.5),
    "Finland": (26.0, 64.0), "Switzerland": (8.2, 46.8), "Austria": (14.6, 47.5),
    "Belgium": (4.5, 50.5), "Czech Republic": (15.5, 49.8), "Greece": (21.8, 39.1),
    "Portugal": (-8.2, 39.6), "Mexico": (-102.5, 23.6), "Argentina": (-63.6, -38.4),
    "Chile": (-71.5, -35.7), "Colombia": (-73.9, 4.6), "Peru": (-75.0, -9.2),
    "South Africa": (24.0, -29.0), "Egypt": (30.8, 26.8), "Nigeria": (8.7, 9.1),
    "Kenya": (37.9, 0.2), "Saudi Arabia": (45.1, 23.9), "Israel": (35.0, 31.5),
    "United Arab Emirates": (54.4, 24.5), "Kazakhstan": (67.3, 48.0),
    # 合规口径：中国香港 / 中国澳门 / 中国台湾均属中国省级行政区，不列为独立国家中心点；
    # 其精确坐标见下方 PROVINCE_CP（与 china.json 同源），国家归属统一为 China。
    "Uzbekistan": (64.6, 41.4),
    "New Zealand": (174.8, -41.0), "Ireland": (-8.2, 53.4), "Denmark": (9.5, 56.3),
    "Hungary": (19.5, 47.2), "Bulgaria": (25.5, 42.7), "Serbia": (21.0, 44.0),
    "Croatia": (16.4, 45.1), "Slovakia": (19.7, 48.7), "Slovenia": (14.5, 46.1),
    "Estonia": (25.0, 59.0), "Latvia": (24.9, 57.0), "Lithuania": (23.9, 55.2),
    "Belarus": (27.9, 53.7), "Moldova": (28.4, 47.4), "Azerbaijan": (47.6, 40.1),
    "Georgia": (43.4, 42.3), "Armenia": (45.0, 40.1), "Cambodia": (104.9, 12.6),
    "Myanmar": (96.5, 21.0), "Laos": (103.7, 18.5), "Nepal": (84.1, 28.4),
    "Sri Lanka": (80.8, 7.9), "Mongolia": (103.8, 46.9), "Afghanistan": (66.0, 34.5),
    "Iraq": (43.7, 33.2), "Syria": (38.5, 34.8), "Jordan": (36.2, 30.6),
    "Lebanon": (35.9, 33.9), "Qatar": (51.2, 25.3), "Kuwait": (47.5, 29.3),
    "Bahrain": (50.6, 26.0), "Oman": (56.1, 21.5), "Yemen": (47.4, 15.4),
    "Morocco": (-6.0, 32.0), "Algeria": (2.6, 28.0), "Tunisia": (9.6, 34.1),
    "Libya": (17.4, 27.0), "Sudan": (29.9, 15.5), "Ethiopia": (40.5, 9.1),
    "Ghana": (-1.2, 7.9), "Tanzania": (34.9, -6.4), "Uganda": (32.3, 1.3),
    "Zimbabwe": (29.8, -19.0), "Zambia": (27.8, -15.4), "Angola": (17.9, -12.3),
    "Venezuela": (-66.6, 6.4), "Ecuador": (-78.5, -1.5), "Bolivia": (-64.7, -16.5),
    "Paraguay": (-58.4, -23.4), "Uruguay": (-56.0, -33.0), "Cuba": (-79.5, 21.5),
    "Dominican Republic": (-70.5, 19.0), "Guatemala": (-90.2, 15.7),
    "Costa Rica": (-84.2, 10.0), "Panama": (-80.1, 9.0), "Jamaica": (-77.3, 18.1),
    # === FUNC-14 全量补齐：从 world.json 几何质心计算的 112 国中心坐标（2026-12-20）===
    # 坐标来自地图数据本身，自洽且与 world.json 严格同源；均为大致中心，仅供态势展示。
    'Aland': (19.81, 60.22), 'Albania': (20.05, 41.14), 'American Samoa': (-170.7, -14.31),
    'Andorra': (1.56, 42.54), 'Antigua and Barb.': (-61.81, 17.08), 'Bahamas': (-76.07, 24.22),
    'Barbados': (-59.55, 13.17), 'Belize': (-88.53, 17.24), 'Benin': (2.33, 9.64),
    'Bermuda': (-64.75, 32.32), 'Bhutan': (90.4, 27.41), 'Bosnia and Herz.': (17.77, 44.18),
    'Botswana': (23.79, -22.18), 'Br. Indian Ocean Ter.': (72.44, -7.35), 'Brunei': (114.8, 4.55),
    'Burkina Faso': (-1.76, 12.27), 'Burundi': (29.88, -3.36), 'Cameroon': (12.74, 5.69),
    'Cape Verde': (-23.98, 16.1), 'Cayman Is.': (-80.56, 19.52), 'Central African Rep.': (20.46, 6.56),
    'Chad': (18.65, 15.33), 'Comoros': (43.78, -12.04), 'Congo': (15.22, -0.84),
    'Curaçao': (-68.97, 12.19), 'Cyprus': (32.97, 34.91), 'Czech Rep.': (15.33, 49.72),
    "Côte d'Ivoire": (-5.57, 7.62), 'Dem. Rep. Congo': (23.64, -2.88), 'Dem. Rep. Korea': (127.2, 40.15),
    'Djibouti': (42.56, 11.76), 'Dominica': (-61.35, 15.43), 'Dominican Rep.': (-70.53, 18.9),
    'El Salvador': (-88.89, 13.75), 'Eq. Guinea': (10.07, 2.0), 'Eritrea': (38.98, 15.42),
    'Faeroe Is.': (-6.86, 62.18), 'Falkland Is.': (-59.58, -51.71), 'Fiji': (94.93, -17.21),
    'Fr. Polynesia': (-143.45, -13.15), 'Fr. S. Antarctic Lands': (67.11, -48.86), 'Gabon': (11.79, -0.59),
    'Gambia': (-15.44, 13.45), 'Greenland': (-41.47, 74.32), 'Grenada': (-61.68, 12.14),
    'Guam': (144.79, 13.45), 'Guinea': (-10.94, 10.43), 'Guinea-Bissau': (-15.18, 11.91),
    'Guyana': (-58.99, 4.79), 'Haiti': (-72.72, 18.9), 'Heard I. and McDonald Is.': (73.52, -53.09),
    'Honduras': (-86.61, 14.82), 'Iceland': (-18.54, 64.99), 'Isle of Man': (-4.54, 54.22),
    'Jersey': (-2.16, 49.22), 'Kiribati': (-158.01, 2.54), 'Korea': (127.51, 35.83),
    'Kyrgyzstan': (74.54, 41.46), 'Lao PDR': (103.74, 18.51), 'Lesotho': (28.23, -29.58),
    'Liberia': (-9.32, 6.45), 'Liechtenstein': (9.51, 47.13), 'Luxembourg': (6.07, 49.76),
    'Macedonia': (21.69, 41.59), 'Madagascar': (46.99, -18.82), 'Malawi': (34.29, -13.22),
    'Mali': (-3.54, 17.35), 'Malta': (14.45, 35.88), 'Mauritania': (-10.65, 20.23),
    'Mauritius': (57.57, -20.27), 'Micronesia': (149.3, 8.05), 'Montenegro': (19.22, 42.79),
    'Montserrat': (-62.19, 16.75), 'Mozambique': (35.53, -17.29), 'N. Cyprus': (33.56, 35.26),
    'N. Mariana Is.': (145.76, 15.2), 'Namibia': (17.22, -22.13), 'New Caledonia': (166.74, -21.44),
    'Nicaragua': (-85.04, 12.84), 'Niger': (9.39, 17.42), 'Niue': (-169.86, -19.04),
    'Palau': (134.59, 7.54), 'Palestine': (35.0, 31.81), 'Papua New Guinea': (148.85, -6.43),
    'Puerto Rico': (-66.14, 18.2), 'Rwanda': (29.93, -1.99), 'S. Geo. and S. Sandw. Is.': (-36.63, -54.39),
    'S. Sudan': (30.24, 7.3), 'Saint Helena': (-5.73, -15.97), 'Saint Lucia': (-60.96, 13.89),
    'Samoa': (-172.13, -13.78), 'Senegal': (-14.47, 14.36), 'Seychelles': (55.47, -4.66),
    'Siachen Glacier': (77.18, 35.39), 'Sierra Leone': (-11.86, 8.47), 'Solomon Is.': (159.42, -8.92),
    'Somalia': (45.85, 6.07), 'St. Pierre and Miquelon': (-56.34, 46.92), 'St. Vin. and Gren.': (-61.19, 13.27),
    'Suriname': (-55.91, 4.12), 'Swaziland': (31.48, -26.55), 'São Tomé and Principe': (6.92, 0.78),
    'Tajikistan': (70.98, 38.6), 'Timor-Leste': (125.55, -8.8), 'Togo': (0.96, 8.51),
    'Tonga': (-174.66, -20.04), 'Trinidad and Tobago': (-61.29, 10.43), 'Turkmenistan': (59.38, 39.11),
    'Turks and Caicos Is.': (-72.27, 21.8), 'U.S. Virgin Is.': (-64.75, 17.75), 'Vanuatu': (167.93, -16.38),
    'W. Sahara': (-13.1, 24.73),

}

# 国家名多语言别名 -> world.json name
COUNTRY_ALIAS = {
    "美国": "United States", "us": "United States", "usa": "United States",
    "中国": "China", "cn": "China", "俄罗斯": "Russia", "ru": "Russia",
    "德国": "Germany", "de": "Germany", "英国": "United Kingdom", "gb": "United Kingdom",
    "法国": "France", "fr": "France", "日本": "Japan", "jp": "Japan",
    "韩国": "South Korea", "kr": "South Korea", "印度": "India", "in": "India",
    "巴西": "Brazil", "br": "Brazil", "加拿大": "Canada", "ca": "Canada",
    "澳大利亚": "Australia", "au": "Australia", "意大利": "Italy", "it": "Italy",
    "西班牙": "Spain", "es": "Spain", "荷兰": "Netherlands", "nl": "Netherlands",
    "土耳其": "Turkey", "tr": "Turkey", "伊朗": "Iran", "ir": "Iran",
    "越南": "Vietnam", "vn": "Vietnam", "泰国": "Thailand", "th": "Thailand",
    "新加坡": "Singapore", "sg": "Singapore", "马来西亚": "Malaysia", "my": "Malaysia",
    "印度尼西亚": "Indonesia", "id": "Indonesia", "菲律宾": "Philippines", "ph": "Philippines",
    "巴基斯坦": "Pakistan", "pk": "Pakistan", "乌克兰": "Ukraine", "ua": "Ukraine",
    "波兰": "Poland", "pl": "Poland",
    # 合规口径（红线）：港澳台一律归属 China，不作为独立国家解析或显示
    "中国香港": "China", "中国澳门": "China", "中国台湾": "China",
    "香港": "China", "澳门": "China", "台湾": "China",
    "hong kong": "China", "hk": "China", "macao": "China", "macau": "China",
    "mo": "China", "taiwan": "China", "tw": "China",
    "尼日利亚": "Nigeria", "ng": "Nigeria", "南非": "South Africa", "za": "South Africa",
    # === 全量补齐：COUNTRY 109 国的中文译名（2026-12-19 FUNC-06，举一反三，见开发行为准则第十节）===
    # 覆盖规则：COUNTRY 中每个国家的标准名都有对应中文译名，消除全球柱状图/报告的中英混排。
    "孟加拉国": "Bangladesh", "罗马尼亚": "Romania", "瑞典": "Sweden", "挪威": "Norway",
    "芬兰": "Finland", "瑞士": "Switzerland", "奥地利": "Austria", "比利时": "Belgium",
    "捷克": "Czech Republic", "希腊": "Greece", "葡萄牙": "Portugal", "墨西哥": "Mexico",
    "阿根廷": "Argentina", "智利": "Chile", "哥伦比亚": "Colombia", "秘鲁": "Peru",
    "埃及": "Egypt", "肯尼亚": "Kenya", "沙特阿拉伯": "Saudi Arabia", "以色列": "Israel",
    "阿联酋": "United Arab Emirates", "哈萨克斯坦": "Kazakhstan", "乌兹别克斯坦": "Uzbekistan",
    "新西兰": "New Zealand", "爱尔兰": "Ireland", "丹麦": "Denmark", "匈牙利": "Hungary",
    "保加利亚": "Bulgaria", "塞尔维亚": "Serbia", "克罗地亚": "Croatia", "斯洛伐克": "Slovakia",
    "斯洛文尼亚": "Slovenia", "爱沙尼亚": "Estonia", "拉脱维亚": "Latvia", "立陶宛": "Lithuania",
    "白俄罗斯": "Belarus", "摩尔多瓦": "Moldova", "阿塞拜疆": "Azerbaijan", "格鲁吉亚": "Georgia",
    "亚美尼亚": "Armenia", "柬埔寨": "Cambodia", "缅甸": "Myanmar", "老挝": "Laos",
    "尼泊尔": "Nepal", "斯里兰卡": "Sri Lanka", "蒙古": "Mongolia", "阿富汗": "Afghanistan",
    "伊拉克": "Iraq", "叙利亚": "Syria", "约旦": "Jordan", "黎巴嫩": "Lebanon",
    "卡塔尔": "Qatar", "科威特": "Kuwait", "巴林": "Bahrain", "阿曼": "Oman",
    "也门": "Yemen", "摩洛哥": "Morocco", "阿尔及利亚": "Algeria", "突尼斯": "Tunisia",
    "利比亚": "Libya", "苏丹": "Sudan", "埃塞俄比亚": "Ethiopia", "加纳": "Ghana",
    "坦桑尼亚": "Tanzania", "乌干达": "Uganda", "津巴布韦": "Zimbabwe", "赞比亚": "Zambia",
    "安哥拉": "Angola", "委内瑞拉": "Venezuela", "厄瓜多尔": "Ecuador", "玻利维亚": "Bolivia",
    "巴拉圭": "Paraguay", "乌拉圭": "Uruguay", "古巴": "Cuba", "多米尼加": "Dominican Republic",
    "危地马拉": "Guatemala", "哥斯达黎加": "Costa Rica", "巴拿马": "Panama", "牙买加": "Jamaica",
}

# ---------------------------------------------------------------------------
# FUNC-17：权威显示译名表（英文名 -> 中文名），供柱状图/地图标签/报告显示使用。
# 先继承 COUNTRY_ALIAS 已有的 109 国，再一次性补齐 FUNC-14 扩到 215 国时遗漏的
# 112 国译名（举一反三，见开发行为准则第十节）。以 ISO_COUNTRY ∪ COUNTRY 全集
# 为分母，保证 221 个英文名全部有中文显示，杜绝 Mauritius 这类漏译冒英文。
# 与 COUNTRY_ALIAS（中文/别名 -> 英文，用于解析）职责分离：本表只管显示。
# ---------------------------------------------------------------------------
COUNTRY_CN = {}
for _cn, _en in COUNTRY_ALIAS.items():
    COUNTRY_CN.setdefault(_en, _cn)
# 合规口径：China 的唯一中文显示名恒为「中国」，港澳台不再产生独立国家译名
COUNTRY_CN["China"] = "中国"
COUNTRY_CN.update({
    'Aland': '奥兰群岛', 'Albania': '阿尔巴尼亚', 'American Samoa': '美属萨摩亚',
    'Andorra': '安道尔', 'Antigua and Barb.': '安提瓜和巴布达', 'Bahamas': '巴哈马',
    'Barbados': '巴巴多斯', 'Belize': '伯利兹', 'Benin': '贝宁', 'Bermuda': '百慕大',
    'Bhutan': '不丹', 'Bosnia and Herz.': '波黑', 'Botswana': '博茨瓦纳',
    'Br. Indian Ocean Ter.': '英属印度洋领地', 'Brunei': '文莱',
    'Burkina Faso': '布基纳法索', 'Burundi': '布隆迪', 'Cameroon': '喀麦隆',
    'Cape Verde': '佛得角', 'Cayman Is.': '开曼群岛', 'Central African Rep.': '中非',
    'Chad': '乍得', 'Comoros': '科摩罗', 'Congo': '刚果（布）', 'Curaçao': '库拉索',
    'Cyprus': '塞浦路斯', 'Czech Rep.': '捷克', "Côte d'Ivoire": '科特迪瓦',
    'Dem. Rep. Congo': '刚果（金）', 'Dem. Rep. Korea': '朝鲜', 'Djibouti': '吉布提',
    'Dominica': '多米尼克', 'Dominican Rep.': '多米尼加', 'El Salvador': '萨尔瓦多',
    'Eq. Guinea': '赤道几内亚', 'Eritrea': '厄立特里亚', 'Faeroe Is.': '法罗群岛',
    'Falkland Is.': '福克兰群岛', 'Fiji': '斐济', 'Fr. Polynesia': '法属波利尼西亚',
    'Fr. S. Antarctic Lands': '法属南方和南极领地', 'Gabon': '加蓬', 'Gambia': '冈比亚',
    'Greenland': '格陵兰', 'Grenada': '格林纳达', 'Guam': '关岛', 'Guinea': '几内亚',
    'Guinea-Bissau': '几内亚比绍', 'Guyana': '圭亚那', 'Haiti': '海地',
    'Heard I. and McDonald Is.': '赫德岛和麦克唐纳群岛', 'Honduras': '洪都拉斯',
    'Iceland': '冰岛', 'Isle of Man': '马恩岛', 'Jersey': '泽西岛',
    'Kiribati': '基里巴斯', 'Korea': '韩国', 'Kyrgyzstan': '吉尔吉斯斯坦',
    'Lao PDR': '老挝', 'Lesotho': '莱索托', 'Liberia': '利比里亚',
    'Liechtenstein': '列支敦士登', 'Luxembourg': '卢森堡', 'Macedonia': '北马其顿',
    'Madagascar': '马达加斯加', 'Malawi': '马拉维', 'Mali': '马里', 'Malta': '马耳他',
    'Mauritania': '毛里塔尼亚', 'Mauritius': '毛里求斯', 'Micronesia': '密克罗尼西亚',
    'Montenegro': '黑山', 'Montserrat': '蒙特塞拉特', 'Mozambique': '莫桑比克',
    'N. Cyprus': '北塞浦路斯', 'N. Mariana Is.': '北马里亚纳群岛', 'Namibia': '纳米比亚',
    'New Caledonia': '新喀里多尼亚', 'Nicaragua': '尼加拉瓜', 'Niger': '尼日尔',
    'Niue': '纽埃', 'Palau': '帕劳', 'Palestine': '巴勒斯坦',
    'Papua New Guinea': '巴布亚新几内亚', 'Puerto Rico': '波多黎各', 'Rwanda': '卢旺达',
    'S. Geo. and S. Sandw. Is.': '南乔治亚和南桑威奇群岛', 'S. Sudan': '南苏丹',
    'Saint Helena': '圣赫勒拿', 'Saint Lucia': '圣卢西亚', 'Samoa': '萨摩亚',
    'Senegal': '塞内加尔', 'Seychelles': '塞舌尔', 'Siachen Glacier': '锡亚琴冰川',
    'Sierra Leone': '塞拉利昂', 'Solomon Is.': '所罗门群岛', 'Somalia': '索马里',
    'St. Pierre and Miquelon': '圣皮埃尔和密克隆', 'St. Vin. and Gren.': '圣文森特和格林纳丁斯',
    'Suriname': '苏里南', 'Swaziland': '斯威士兰', 'São Tomé and Principe': '圣多美和普林西比',
    'Tajikistan': '塔吉克斯坦', 'Timor-Leste': '东帝汶', 'Togo': '多哥', 'Tonga': '汤加',
    'Trinidad and Tobago': '特立尼达和多巴哥', 'Turkmenistan': '土库曼斯坦',
    'Turks and Caicos Is.': '特克斯和凯科斯群岛', 'U.S. Virgin Is.': '美属维尔京群岛',
    'Vanuatu': '瓦努阿图', 'W. Sahara': '西撒哈拉',
})

# COUNTRY 全名的大小写不敏感索引（COUNTRY 的 key 首字母大写，原 lower() 直查永远失败）
_COUNTRY_LOWER = {k.lower(): k for k in COUNTRY}

# ---------------------------------------------------------------------------
# ISO 3166-1 alpha-2 -> world.json name（权威全集，Natural Earth 命名）
# 用途：xdb 每条归属地末尾都带 ISO 码（28/28 实测），用码直接定位国家，
# 不再靠"空格拼字符串再分词猜国家"——多词国名（United States / Viet nam 等）
# 曾被空格切断导致识别失败，ISO 码通道彻底绕开该问题。
# 覆盖 world.json 全部 215 个 feature（FUNC-14，2026-12-20，举一反三一次做全）。
# ---------------------------------------------------------------------------
ISO_COUNTRY = {
    'AF':'Afghanistan','AX':'Aland','AL':'Albania','DZ':'Algeria','AS':'American Samoa',
    'AD':'Andorra','AO':'Angola','AG':'Antigua and Barb.','AR':'Argentina','AM':'Armenia',
    'AU':'Australia','AT':'Austria','AZ':'Azerbaijan','BS':'Bahamas','BH':'Bahrain',
    'BD':'Bangladesh','BB':'Barbados','BY':'Belarus','BE':'Belgium','BZ':'Belize',
    'BJ':'Benin','BM':'Bermuda','BT':'Bhutan','BO':'Bolivia','BA':'Bosnia and Herz.',
    'BW':'Botswana','IO':'Br. Indian Ocean Ter.','BR':'Brazil','BN':'Brunei','BG':'Bulgaria',
    'BF':'Burkina Faso','BI':'Burundi','KH':'Cambodia','CM':'Cameroon','CA':'Canada',
    'CV':'Cape Verde','KY':'Cayman Is.','CF':'Central African Rep.','TD':'Chad','CL':'Chile',
    'CN':'China','CO':'Colombia','KM':'Comoros','CG':'Congo','CR':'Costa Rica','HR':'Croatia',
    'CU':'Cuba','CW':'Curaçao','CY':'Cyprus','CZ':'Czech Rep.',"CI":"Côte d'Ivoire",
    'CD':'Dem. Rep. Congo','KP':'Dem. Rep. Korea','DK':'Denmark','DJ':'Djibouti','DM':'Dominica',
    'DO':'Dominican Rep.','EC':'Ecuador','EG':'Egypt','SV':'El Salvador','GQ':'Eq. Guinea',
    'ER':'Eritrea','EE':'Estonia','ET':'Ethiopia','FO':'Faeroe Is.','FK':'Falkland Is.',
    'FJ':'Fiji','FI':'Finland','PF':'Fr. Polynesia','TF':'Fr. S. Antarctic Lands','FR':'France',
    'GA':'Gabon','GM':'Gambia','GE':'Georgia','DE':'Germany','GH':'Ghana','GR':'Greece',
    'GL':'Greenland','GD':'Grenada','GU':'Guam','GT':'Guatemala','GN':'Guinea',
    'GW':'Guinea-Bissau','GY':'Guyana','HT':'Haiti','HM':'Heard I. and McDonald Is.',
    'HN':'Honduras','HU':'Hungary','IS':'Iceland','IN':'India','ID':'Indonesia','IR':'Iran',
    'IQ':'Iraq','IE':'Ireland','IM':'Isle of Man','IL':'Israel','IT':'Italy','JM':'Jamaica',
    'JP':'Japan','JE':'Jersey','JO':'Jordan','KZ':'Kazakhstan','KE':'Kenya','KI':'Kiribati',
    'KR':'Korea','KW':'Kuwait','KG':'Kyrgyzstan','LA':'Lao PDR','LV':'Latvia','LB':'Lebanon',
    'LS':'Lesotho','LR':'Liberia','LY':'Libya','LI':'Liechtenstein','LT':'Lithuania',
    'LU':'Luxembourg','MK':'Macedonia','MG':'Madagascar','MW':'Malawi','MY':'Malaysia',
    'ML':'Mali','MT':'Malta','MR':'Mauritania','MU':'Mauritius','MX':'Mexico','FM':'Micronesia',
    'MD':'Moldova','MN':'Mongolia','ME':'Montenegro','MS':'Montserrat','MA':'Morocco',
    'MZ':'Mozambique','MM':'Myanmar','NA':'Namibia','NP':'Nepal','NL':'Netherlands',
    'NC':'New Caledonia','NZ':'New Zealand','NI':'Nicaragua','NE':'Niger','NG':'Nigeria',
    'NU':'Niue','NO':'Norway','OM':'Oman','PK':'Pakistan','PW':'Palau','PS':'Palestine',
    'PA':'Panama','PG':'Papua New Guinea','PY':'Paraguay','PE':'Peru','PH':'Philippines',
    'PL':'Poland','PT':'Portugal','PR':'Puerto Rico','QA':'Qatar','RO':'Romania','RU':'Russia',
    'RW':'Rwanda','GS':'S. Geo. and S. Sandw. Is.','SS':'S. Sudan','SH':'Saint Helena',
    'LC':'Saint Lucia','WS':'Samoa','SA':'Saudi Arabia','SN':'Senegal','RS':'Serbia',
    'SC':'Seychelles','SL':'Sierra Leone','SG':'Singapore','SK':'Slovakia','SI':'Slovenia',
    'SB':'Solomon Is.','SO':'Somalia','ZA':'South Africa','ES':'Spain','LK':'Sri Lanka',
    'PM':'St. Pierre and Miquelon','VC':'St. Vin. and Gren.','SD':'Sudan','SR':'Suriname',
    'SZ':'Swaziland','SE':'Sweden','CH':'Switzerland','SY':'Syria','ST':'São Tomé and Principe',
    'TJ':'Tajikistan','TZ':'Tanzania','TH':'Thailand','TL':'Timor-Leste','TG':'Togo','TO':'Tonga',
    'TT':'Trinidad and Tobago','TN':'Tunisia','TR':'Turkey','TM':'Turkmenistan',
    'TC':'Turks and Caicos Is.','VI':'U.S. Virgin Is.','UG':'Uganda','UA':'Ukraine',
    'AE':'United Arab Emirates','GB':'United Kingdom','US':'United States','UY':'Uruguay',
    'UZ':'Uzbekistan','VU':'Vanuatu','VE':'Venezuela','VN':'Vietnam','EH':'W. Sahara',
    'YE':'Yemen','ZM':'Zambia','ZW':'Zimbabwe',
    # 合规口径（红线）：HK / MO / TW 的 ISO 码一律归属 China，不派生独立国家名
    'HK':'China','MO':'China','TW':'China',
    # 无 ISO 官方码的 2 个地图 feature，用占位键保证全集覆盖
    '-1':'N. Cyprus','-2':'Siachen Glacier',
}

# 常见城市大致坐标（经度, 纬度）——优先覆盖攻击高发来源与国内城市
CITY = {
    # 国内
    "北京": (116.4, 39.9), "上海": (121.5, 31.2), "广州": (113.3, 23.1),
    "深圳": (114.1, 22.5), "秦皇岛": (119.6, 39.9), "杭州": (120.2, 30.3),
    "南京": (118.8, 32.1), "成都": (104.1, 30.6), "重庆": (106.5, 29.6),
    "武汉": (114.3, 30.6), "西安": (108.9, 34.3), "天津": (117.2, 39.1),
    "苏州": (120.6, 31.3), "郑州": (113.6, 34.7), "长沙": (112.9, 28.2),
    "青岛": (120.4, 36.1), "沈阳": (123.4, 41.8), "大连": (121.6, 38.9),
    "济南": (117.0, 36.7), "福州": (119.3, 26.1), "厦门": (118.1, 24.5),
    "合肥": (117.3, 31.8), "昆明": (102.7, 25.0), "贵阳": (106.6, 26.6),
    "南昌": (115.9, 28.7), "太原": (112.5, 37.9), "石家庄": (114.5, 38.0),
    "哈尔滨": (126.6, 45.8), "长春": (125.3, 43.9), "呼和浩特": (111.7, 40.8),
    "兰州": (103.8, 36.1), "乌鲁木齐": (87.6, 43.8), "南宁": (108.3, 22.8),
    "海口": (110.3, 20.0), "拉萨": (91.1, 29.7), "银川": (106.3, 38.5),
    "西宁": (101.8, 36.6), "无锡": (120.3, 31.5), "宁波": (121.6, 29.9),
    "温州": (120.7, 28.0), "佛山": (113.1, 23.0), "东莞": (113.7, 23.0),
    "珠海": (113.6, 22.3), "中山": (113.4, 22.5), "惠州": (114.4, 23.1),
    "香港": (114.2, 22.3), "台北": (121.6, 25.0), "高雄": (120.3, 22.6),
    # 美国
    "ashburn": (-77.5, 39.0), "miami": (-80.2, 25.8), "losangeles": (-118.2, 34.1),
    "newyork": (-74.0, 40.7), "seattle": (-122.3, 47.6), "chicago": (-87.6, 41.9),
    "mountainview": (-122.1, 37.4), "sanfrancisco": (-122.4, 37.8), "dallas": (-96.8, 32.8),
    "houston": (-95.4, 29.8), "denver": (-105.0, 39.7), "atlanta": (-84.4, 33.7),
    "washington": (-77.0, 38.9), "boston": (-71.1, 42.4), "phoenix": (-112.1, 33.4),
    "lasvegas": (-115.1, 36.2), "san jose": (-121.9, 37.3), "sanjose": (-121.9, 37.3),
    # 其他常见
    "london": (-0.1, 51.5), "paris": (2.35, 48.9), "frankfurt": (8.7, 50.1),
    "amsterdam": (4.9, 52.4), "moscow": (37.6, 55.8), "tokyo": (139.7, 35.7),
    "seoul": (127.0, 37.6), "singapore": (103.8, 1.35), "hongkong": (114.2, 22.3),
    "sydney": (151.2, -33.9), "toronto": (-79.4, 43.7), "mumbai": (72.9, 19.1),
    "madrid": (-3.7, 40.4), "milan": (9.2, 45.5), "zurich": (8.5, 47.4),
}

# 州/省名 -> 中心坐标（当没有精确城市时的次级定位）
REGION = {
    "virginia": (-78.7, 37.4), "florida": (-81.5, 28.6), "california": (-119.7, 36.7),
    "washington": (-120.5, 47.4), "newyork": (-75.5, 43.0), "texas": (-99.9, 31.5),
    "illinois": (-89.0, 40.0), "georgia": (-83.4, 32.7), "arizona": (-111.7, 34.0),
    "colorado": (-105.5, 39.0), "massachusetts": (-71.8, 42.2),
    "河北省": (115.5, 38.5), "北京市": (116.4, 39.9), "上海市": (121.5, 31.2),
    "广东省": (113.4, 23.3), "浙江省": (120.2, 29.2), "江苏省": (119.5, 33.0),
    "山东省": (118.0, 36.4), "四川省": (102.9, 30.6), "湖北省": (112.3, 30.9),
    "河南省": (113.5, 33.9), "辽宁省": (122.6, 41.3), "福建省": (118.3, 26.1),
}


def _tokens(text):
    import re
    return re.split(r"\s+", (text or "").strip())


@functools.lru_cache(maxsize=4096)
def country_of(location, iso_hint=""):
    """从归属地文本解析出 world.json 使用的国家名。

    FUNC-14（2026-12-20）：新增两条优先通道，解决多词国名被空格切断、
    112 国无译名导致识别失败的问题：
      1) iso_hint / 文本末尾 ISO 码 -> world.json name（最可靠，xdb 每条都带码）；
      2) 英文名全集直查（先整串、再多词组合、再单词）；
      3) 原有中文别名兜底。
    """
    # 通道 1：ISO 码（外部显式传入优先，否则取文本最后一个 token）
    code = (iso_hint or "").strip().upper()
    if not code:
        toks0 = _tokens(location)
        if toks0 and len(toks0[-1]) == 2 and toks0[-1].isupper():
            code = toks0[-1]
    if code and code in ISO_COUNTRY:
        return ISO_COUNTRY[code]

    toks = _tokens(location)
    # 通道 2：英文名全集。先整串匹配（多词国名），再逐词滑动组合，最后单词
    whole = (location or "").strip()
    if whole.lower() in _COUNTRY_LOWER:
        return _COUNTRY_LOWER[whole.lower()]
    for n in (4, 3, 2):
        for i in range(len(toks) - n + 1):
            combo = " ".join(toks[i:i + n]).lower()
            if combo in _COUNTRY_LOWER:
                return _COUNTRY_LOWER[combo]
            if combo in COUNTRY_ALIAS:
                return COUNTRY_ALIAS[combo]
    # 通道 3：单词 / 中文别名
    for t in toks:
        key = t.lower()
        if key in _COUNTRY_LOWER:
            return _COUNTRY_LOWER[key]
        if key in COUNTRY_ALIAS:
            return COUNTRY_ALIAS[key]
        if t in COUNTRY_ALIAS:
            return COUNTRY_ALIAS[t]
    return ""


# 合规口径（红线）唯一权威判定：国内 / 国外。
# 末位 ISO 码优先（CN/HK/MO/TW -> 国内，其余有效 ISO -> 国外），
# 避免把「Romania ... Hong Kong M247 ... RO」这类含境外ISP地名的国外 IP 误判为国内；
# 无 ISO 或属中国 ISO 时，再按 country_of（港澳台别名已统一归并 China）与省级名判定。
# server.py、report_generator.py 全链路统一调用本函数，禁止另立口径。
@functools.lru_cache(maxsize=4096)
def is_domestic(location, iso_hint=""):
    code = (iso_hint or "").strip().upper()
    if not code:
        toks0 = _tokens(location)
        if toks0 and len(toks0[-1]) == 2 and toks0[-1].isupper():
            code = toks0[-1]
    if code and code in ISO_COUNTRY:
        return code in ("CN", "HK", "MO", "TW")
    return country_of(location, iso_hint) == "China" or bool(province_name(location))


def city_coord(location):
    """从归属地文本解析城市坐标；找不到城市则退回州/省坐标；都没有返回 None。"""
    toks = _tokens(location)
    # 先试相邻两词组合（如 Mountain View / San Jose / New York）
    for i in range(len(toks) - 1):
        combo = (toks[i] + toks[i + 1]).lower()
        if combo in CITY:
            return CITY[combo]
    for t in toks:
        key = t.lower().replace("市", "").replace("省", "")
        if t in CITY:
            return CITY[t]
        if key in CITY:
            return CITY[key]
    for t in toks:
        key = t.lower().replace("市", "").replace("省", "")
        if key in REGION:
            return REGION[key]
        if t in REGION:
            return REGION[t]
    return None


def country_coord(name):
    return COUNTRY.get(name)


# ---------------------------------------------------------------------------
# 省级归一与中心点：国内第一层按省级聚合、省级点位定位使用。
# 中心点直接取 china.json 每个省级 feature 的 properties.cp（地图自带中心点），
# 保证「点位落在中国地图上该省的几何中心」，不再依赖手写坐标或国家中心回退。
# server.py 启动时会用 china.json 的 cp 覆盖本表，确保与地图严格同源。
# ---------------------------------------------------------------------------
PROVINCE_CP = {
    "台湾": (121.509062, 24.044332), "河北": (114.502461, 38.045474),
    "山西": (111.849248, 36.857014), "内蒙古": (111.670801, 41.818311),
    "辽宁": (123.429096, 41.796767), "吉林": (125.3245, 43.886841),
    "黑龙江": (128.642464, 46.756967), "江苏": (119.767413, 33.041544),
    "浙江": (120.153576, 29.287459), "安徽": (117.283042, 31.26119),
    "福建": (118.306239, 26.075302), "江西": (115.592151, 27.676493),
    "山东": (118.000923, 36.275807), "河南": (113.665412, 33.757975),
    "湖北": (113.298572, 30.684355), "湖南": (111.782279, 28.09409),
    "广东": (113.280637, 23.125178), "广西": (108.320004, 22.82402),
    "海南": (109.83119, 19.031971), "四川": (104.065735, 30.659462),
    "贵州": (106.713478, 26.578343), "云南": (101.512251, 24.740609),
    "西藏": (89.132212, 30.860361), "陕西": (108.948024, 34.263161),
    "甘肃": (103.823557, 36.058039), "青海": (96.778916, 35.623178),
    "宁夏": (106.278179, 37.26637), "新疆": (85.617733, 40.792818),
    "北京": (116.405285, 39.904989), "天津": (117.190182, 39.125596),
    "上海": (121.472644, 31.231706), "重庆": (107.304962, 29.533155),
    "香港": (114.173355, 22.320048), "澳门": (113.54909, 22.198951),
}

# 省级别名/全称 -> china.json 规范简称。离线库返回全称时据此归一。
PROVINCE_ALIAS = {
    "香港特别行政区": "香港", "香港特区": "香港", "中国香港": "香港", "香港": "香港",
    "hong kong": "香港", "hongkong": "香港", "hk": "香港",
    "澳门特别行政区": "澳门", "澳门特区": "澳门", "中国澳门": "澳门", "澳门": "澳门",
    "macao": "澳门", "macau": "澳门", "mo": "澳门",
    "台湾省": "台湾", "中国台湾": "台湾", "台湾": "台湾", "taiwan": "台湾", "tw": "台湾",
    "中国 香港": "香港", "中国 澳门": "澳门", "中国 台湾": "台湾",
    "内蒙古自治区": "内蒙古", "内蒙古": "内蒙古",
    "广西壮族自治区": "广西", "广西": "广西",
    "西藏自治区": "西藏", "西藏": "西藏",
    "宁夏回族自治区": "宁夏", "宁夏": "宁夏",
    "新疆维吾尔自治区": "新疆", "新疆": "新疆",
}
for _p in PROVINCE_CP:
    PROVINCE_ALIAS.setdefault(_p, _p)
    PROVINCE_ALIAS.setdefault(_p + "省", _p)
    PROVINCE_ALIAS.setdefault(_p + "市", _p)


def province_name(location):
    """从归属地文本解析省级规范简称（如『中国 香港特别行政区 优刻得信息 CN』-> 香港、
    『Hong Kong Kowloon ... HK』-> 香港）。只取中国境内省级，非中国返回空串。
    先试相邻两词组合（覆盖 Hong Kong / 中国 香港），再逐词。"""
    toks = _tokens(location)
    for i in range(len(toks) - 1):
        combo = (toks[i] + " " + toks[i + 1]).strip()
        if combo in PROVINCE_ALIAS:
            return PROVINCE_ALIAS[combo]
        if combo.lower() in PROVINCE_ALIAS:
            return PROVINCE_ALIAS[combo.lower()]
    for t in toks:
        key = t.strip()
        if key in PROVINCE_ALIAS:
            return PROVINCE_ALIAS[key]
        if key.lower() in PROVINCE_ALIAS:
            return PROVINCE_ALIAS[key.lower()]
    return ""


def province_coord(name):
    return PROVINCE_CP.get(name)
