--
-- PostgreSQL database dump
--

-- Dumped from database version 9.6.19
-- Dumped by pg_dump version 9.6.19

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: plpgsql; Type: EXTENSION; Schema: -; Owner: 
--

CREATE EXTENSION IF NOT EXISTS plpgsql WITH SCHEMA pg_catalog;


--
-- Name: EXTENSION plpgsql; Type: COMMENT; Schema: -; Owner: 
--

COMMENT ON EXTENSION plpgsql IS 'PL/pgSQL procedural language';


SET default_tablespace = '';

SET default_with_oids = false;

--
-- Name: equipment; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.equipment (
    site character varying(50),
    area character varying(50),
    production_line character varying(50),
    equipment character varying(50),
    start_time character varying(10)
);


ALTER TABLE public.equipment OWNER TO postgres;

--
-- Name: material; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.material (
    id integer NOT NULL,
    name character varying(20) NOT NULL,
    description character varying(50) NOT NULL,
    description_optional character varying(50),
    unit_of_measure character varying(10) NOT NULL
);


ALTER TABLE public.material OWNER TO postgres;

--
-- Name: material_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.material_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER TABLE public.material_id_seq OWNER TO postgres;

--
-- Name: material_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.material_id_seq OWNED BY public.material.id;


--
-- Name: material_requirement; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.material_requirement (
    product_id character varying(20) NOT NULL,
    material_id integer NOT NULL,
    operation_id integer NOT NULL,
    route_id integer,
    quantity double precision NOT NULL,
    grams_on_scale double precision NOT NULL,
    grams_total double precision NOT NULL,
    quantity_uom character varying(20),
    sub_sequence_id integer NOT NULL
);


ALTER TABLE public.material_requirement OWNER TO postgres;

--
-- Name: operation; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.operation (
    id integer NOT NULL,
    name character varying(20) NOT NULL,
    sequence integer NOT NULL
);


ALTER TABLE public.operation OWNER TO postgres;

--
-- Name: operation_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.operation_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER TABLE public.operation_id_seq OWNER TO postgres;

--
-- Name: operation_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.operation_id_seq OWNED BY public.operation.id;


--
-- Name: order_state; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.order_state (
    state character varying NOT NULL,
    state_options character varying[] NOT NULL,
    is_unique boolean NOT NULL,
    is_init_state boolean NOT NULL,
    backup_state character varying
);


ALTER TABLE public.order_state OWNER TO postgres;

--
-- Name: process_control_form; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.process_control_form (
    id character varying NOT NULL,
    order_id character varying NOT NULL,
    product_id character varying NOT NULL,
    product_description character varying NOT NULL,
    production_line character varying NOT NULL,
    qa_form jsonb NOT NULL,
    reviewed_at timestamp with time zone NOT NULL,
    reviewed_by character varying NOT NULL,
    comment character varying NOT NULL,
    line_lead_form jsonb NOT NULL,
    order_created_at timestamp with time zone NOT NULL,
    checked_by character varying NOT NULL,
    num_out_of_range integer NOT NULL,
    num_of_check integer NOT NULL
);


ALTER TABLE public.process_control_form OWNER TO postgres;

--
-- Name: product; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.product (
    id character varying(20) NOT NULL,
    ingredient jsonb NOT NULL,
    comment character varying(255),
    product_group character varying(50) NOT NULL,
    product_desc character varying(50) NOT NULL
);


ALTER TABLE public.product OWNER TO postgres;

--
-- Name: product_group; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.product_group (
    group_name character varying(50) NOT NULL
);


ALTER TABLE public.product_group OWNER TO postgres;

--
-- Name: qa_check_review; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.qa_check_review (
    process_id character varying(50) NOT NULL,
    reviewed_by character varying NOT NULL,
    num_of_checks integer NOT NULL,
    form_type character varying(20) NOT NULL,
    comment character varying(255),
    time_reviewed timestamp with time zone NOT NULL
);


ALTER TABLE public.qa_check_review OWNER TO postgres;

--
-- Name: qa_product_check; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.qa_product_check (
    checked_by character varying NOT NULL,
    production_line character varying(50) NOT NULL,
    belt_condition character varying(10) NOT NULL,
    product_id character varying(20) NOT NULL,
    product_description character varying(50) NOT NULL,
    "check" jsonb NOT NULL,
    is_manual boolean NOT NULL,
    check_count integer NOT NULL,
    id character varying(60) NOT NULL,
    process_id character varying(50) NOT NULL,
    num_of_mat_out_of_range integer NOT NULL,
    time_checked timestamp with time zone NOT NULL,
    order_id character varying
);


ALTER TABLE public.qa_product_check OWNER TO postgres;

--
-- Name: reason_code; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.reason_code (
    category_id character varying,
    reason_id character varying,
    parent_reason_id character varying
);


ALTER TABLE public.reason_code OWNER TO postgres;

--
-- Name: route; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.route (
    id integer NOT NULL,
    name character varying NOT NULL,
    setup_time_minutes bigint,
    rate_per_mintue double precision,
    efficiency_rate double precision
);


ALTER TABLE public.route OWNER TO postgres;

--
-- Name: route_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.route_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER TABLE public.route_id_seq OWNER TO postgres;

--
-- Name: route_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.route_id_seq OWNED BY public.route.id;


--
-- Name: material id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.material ALTER COLUMN id SET DEFAULT nextval('public.material_id_seq'::regclass);


--
-- Name: operation id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.operation ALTER COLUMN id SET DEFAULT nextval('public.operation_id_seq'::regclass);


--
-- Name: route id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.route ALTER COLUMN id SET DEFAULT nextval('public.route_id_seq'::regclass);


--
-- Data for Name: equipment; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.equipment (site, area, production_line, equipment, start_time) FROM stdin;
Site	\N	\N	\N	\N
Site	Area	\N	\N	\N
Site	Area	Line	\N	\N
Site	Area	Line	cell_screen	\N
Site	Area	Line	tab_process	\N
Site	Area	Line	z_stacker	\N
Site	Area	Line	module_assy	\N
Site	Area	Line	tab_welding	\N
Site	Area	Line	busbar_weld	\N
Site	Area	Line	plate_assy	\N
Site	Area	Line	pouch_seal	\N
Site	Area	Line	leak_tester	\N
Site	Area	Line	eol_tester	\N
\.


--
-- Data for Name: material; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.material (id, name, description, description_optional, unit_of_measure) FROM stdin;
1	RM-CELL	Incoming pouch cell	grade determined upon screening	EA
2	RM-TAB	Tab material/consumable for cell tab processing	\N	EA
3	RM-BUSBAR	Busbar stock for module electrical connection	\N	EA
4	RM-TIM	Thermal interface material used for cooling plate	\N	ML
5	RM-COOL-PLATE	Cooling plate assembly	\N	EA
6	RM-POUCH-SEAL	Pouch sealing film/consumable	\N	EA
\.


--
-- Name: material_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.material_id_seq', 6, true);


--
-- Data for Name: material_requirement; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.material_requirement (product_id, material_id, operation_id, route_id, quantity, grams_on_scale, grams_total, quantity_uom, sub_sequence_id) FROM stdin;
\.


--
-- Data for Name: operation; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.operation (id, name, sequence) FROM stdin;
1	Cell Screening	10
2	Tab Processing	20
3	Z-Fold Stacking	30
4	Module Pre-Assembly	40
5	Laser Tab Welding	50
6	Busbar Welding	60
7	Cooling Plate Assy	70
8	Pouch Pack Sealing	80
9	Helium Leak Test	90
10	Pack EOL Test	100
\.


--
-- Name: operation_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.operation_id_seq', 10, true);


--
-- Data for Name: order_state; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.order_state (state, state_options, is_unique, is_init_state, backup_state) FROM stdin;
planned	{ready}	f	t	\N
ready	{next}	f	f	\N
paused	{next,complete}	f	f	\N
complete	{closed}	f	f	\N
closed	{""}	f	f	\N
next	{running}	t	f	ready
running	{paused,complete}	t	f	complete
\.


--
-- Data for Name: process_control_form; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.process_control_form (id, order_id, product_id, product_description, production_line, qa_form, reviewed_at, reviewed_by, comment, line_lead_form, order_created_at, checked_by, num_out_of_range, num_of_check) FROM stdin;
\.


--
-- Data for Name: product; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.product (id, ingredient, comment, product_group, product_desc) FROM stdin;
1	{"applicators": []}	voltage range 14.4–15.0 V; IR 4–12 mΩ	EV_Pouch_Module	EV-PM-4C-S
2	{"applicators": []}	voltage range 3.60–3.75 V; IR 0.6–1.5 mΩ	EV_Pouch_Module	EV-PM-4C-P
\.


--
-- Data for Name: product_group; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.product_group (group_name) FROM stdin;
EV_Pouch_Module
\.


--
-- Data for Name: qa_check_review; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.qa_check_review (process_id, reviewed_by, num_of_checks, form_type, comment, time_reviewed) FROM stdin;
\.


--
-- Data for Name: qa_product_check; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.qa_product_check (checked_by, production_line, belt_condition, product_id, product_description, "check", is_manual, check_count, id, process_id, num_of_mat_out_of_range, time_checked, order_id) FROM stdin;
\.


--
-- Data for Name: reason_code; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.reason_code (category_id, reason_id, parent_reason_id) FROM stdin;
Planned	\N	\N
Unplanned	\N	\N
Planned	Shutdown	\N
Planned	Break	\N
Planned	Meetings	\N
Planned	Holidays	\N
Unplanned	SCR_FAIL_GRADE	\N
Unplanned	SCR_FAIL_IR	\N
Unplanned	SCR_FAIL_OCV	\N
Unplanned	TAB_TRIM_OUT	\N
Unplanned	TAB_DIRTY_SURFACE	\N
Unplanned	TAB_PROCESS_NG	\N
Unplanned	ZFOLD_ALIGN_OUT	\N
Unplanned	ZFOLD_HEIGHT_OUT	\N
Unplanned	ZFOLD_INSUFFICIENT_CELLS	\N
Unplanned	MOD_ALIGN_OUT	\N
Unplanned	MOD_CLAMP_LOW_HIGH 	\N
Unplanned	LASER_PWR_OUT	\N
Unplanned	LASER_WELD_NG	\N
Unplanned	LASER_WELD_POINTS_LOW	\N
Unplanned	US_ENERGY_OUT	\N
Unplanned	US_TIME_OUT	\N
Unplanned	US_WELD_NG	\N
Unplanned	TIM_VOL_OUT	\N
Unplanned	TIM_THICK_OUT	\N
Unplanned	PLATE_ALIGN_OUT	\N
Unplanned	SEAL_TEMP_OUT	\N
Unplanned	SEAL_PRESS_OUT	\N
Unplanned	SEAL_NG	\N
Unplanned	LEAK_RATE_HIGH	\N
Unplanned	LEAK_TEST_PRESS_OUT	\N
Unplanned	LEAK_TEST_FAIL	\N
Unplanned	EOL_VOLT_OUT	\N
Unplanned	EOL_IR_OUT	\N
Unplanned	EOL_FAIL	\N
\.


--
-- Data for Name: route; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.route (id, name, setup_time_minutes, rate_per_mintue, efficiency_rate) FROM stdin;
\.


--
-- Name: route_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.route_id_seq', 1, false);


--
-- Name: material material_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.material
    ADD CONSTRAINT material_pkey PRIMARY KEY (id);


--
-- Name: operation operation_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.operation
    ADD CONSTRAINT operation_pkey PRIMARY KEY (id);


--
-- Name: operation operation_sequence_key; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.operation
    ADD CONSTRAINT operation_sequence_key UNIQUE (sequence);


--
-- Name: process_control_form process_control_form_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.process_control_form
    ADD CONSTRAINT process_control_form_pkey PRIMARY KEY (id);


--
-- Name: qa_product_check qa_product_check_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.qa_product_check
    ADD CONSTRAINT qa_product_check_pkey PRIMARY KEY (id);


--
-- Name: route route_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.route
    ADD CONSTRAINT route_pkey PRIMARY KEY (id);


--
-- PostgreSQL database dump complete
--

