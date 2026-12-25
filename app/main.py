import sys

from .models import Column, Record
from .utils import *
from .schemas import Sqlite_Schema

import os

# import sqlparse - available if you need it!

database_file_path = sys.argv[1]
command = sys.argv[2]

def read_record(database_file, start_pos):
    """
    takes database file path, start position of record
    returns a Recird
    """
    database_file.seek(start_pos)
    rec_size = get_varint(database_file)
    row_id = get_varint(database_file)
    # header
    header_size, h_byte = get_varint(database_file, True)
    header_size -= h_byte
    # print(header_size)
    columns: list[Column] = []
    while header_size > 0:
        col_serial, col_bytes = get_varint(database_file, True)
        col_size = get_size(col_serial)
        col = Column(col_serial, col_size, None)
        columns.append(col)
        header_size -= col_bytes
    for ind, col in enumerate(columns):
        col_value = get_value(col.serial, database_file)
        if col_value == None:
            col_value = row_id
        columns[ind].value = col_value
    # print(Record(rec_size, row_id, columns))
    return Record(rec_size, row_id, columns)

def fetch_tables():
    """
    Fetch a list of all tables from the root page (stores as records)
    """
    records = []
    with open(database_file_path, "rb") as database_file:
        database_file.seek(100+3)
        table_count = read_big_endian(database_file, 2)
        database_file.seek(100+8)
        cell_start_pos = []
        for i in range(table_count):
            cell_start_pos.append(read_big_endian(database_file, 2))
        for start_pos in cell_start_pos:
            record = read_record(database_file, start_pos)
            records.append(record)
    return records

tables: list[Record] = fetch_tables()

def get_pg_size():
    """
    Sqlite has fixed page sized. returns the page size
    """
    with open(database_file_path, "rb") as database_file:
        database_file.seek(16)
        return read_big_endian(database_file, 2)

db_page_size = get_pg_size()
# print(db_page_size)

# def search(query_table_name: str, query_col_names: str):
#     right_rec = None # gets the table info
#     for table in tables:
#         # print(table, query_table_name)
#         if table.columns[Sqlite_Schema.TABLE_NAME].value == query_table_name:
#             right_rec = table
#             break
#     def get_cols(sql_str: str): # parses the sql string in table info to get list of columns
#         parts = sql_str.split(',')
#         parts[0] = parts[0].split('(')[1]
#         parts[-1] = parts[-1].split(')')[0]
#         col_names = []
#         for part in parts:
#             part = part.strip()
#             words = part.split(' ')
#             col_names.append(words[0])
#         return col_names
#     col_names = get_cols(right_rec.columns[Sqlite_Schema.SQL].value) # variable storing it
#     # col_index = col_names.index(query_col_name)
#     col_indexes = [col_names.index(qcn) for qcn in query_col_names] # gets a query-wise list of indexes for it
#     response = []
#     with open(database_file_path, "rb") as database_file:
#         page_offset = db_page_size*(right_rec.columns[Sqlite_Schema.ROOTPG].value-1) # go to page
#         database_file.seek(page_offset)
#         # page_type = read_big_endian(database_file, 1) # to distinguish bw leaf and root
#         # print(page_type)
#         # start offloading reading page type from here
#         # shift to right offset
#         database_file.seek(2, os.SEEK_CUR)
#         num_rows = read_big_endian(database_file, 2)
#         database_file.seek(page_offset+8)
#         cell_start_pos = []
#         for i in range(num_rows):
#             cell_start_pos.append(read_big_endian(database_file, 2))
#         for start_pos in cell_start_pos:
#             record = read_record(database_file, start_pos+page_offset)
#             # print(record.columns[col_index].col_value)
#             response.append([record.columns[col_index].value for col_index in col_indexes])
#     return response

def search(query_table_name: str, query_col_names: str):
    right_rec = None # gets the table info
    for table in tables:
        # print(table, query_table_name)
        if table.columns[Sqlite_Schema.TABLE_NAME].value == query_table_name:
            right_rec = table
            break
    def get_cols(sql_str: str): # parses the sql string in table info to get list of columns
        parts = sql_str.split(',')
        parts[0] = parts[0].split('(')[1]
        parts[-1] = parts[-1].split(')')[0]
        col_names = []
        for part in parts:
            part = part.strip()
            words = part.split(' ')
            col_names.append(words[0])
        return col_names
    col_names = get_cols(right_rec.columns[Sqlite_Schema.SQL].value) # variable storing it
    # col_index = col_names.index(query_col_name)
    col_indexes = [col_names.index(qcn) for qcn in query_col_names] # gets a query-wise list of indexes for it
    response = []
    with open(database_file_path, "rb") as database_file:
        accumulate_info(database_file, response, right_rec.columns[Sqlite_Schema.ROOTPG].value, col_indexes)
    return response

def accumulate_info(database_file, response_list: list[Record], page_num: int, col_indexes: list[int]):
    """
    recursively reads pages and stores it in a response list
    """
    page_offset = db_page_size*(page_num-1) # go to page
    database_file.seek(page_offset)
    page_type = read_big_endian(database_file, 1) # to distinguish bw leaf and root
    # print(page_type)
    database_file.seek(2, os.SEEK_CUR) # start of content
    num_rows = read_big_endian(database_file, 2)
    if page_type == 13:
        # leaf page - just push everything and return
        cell_start_pos = []
        database_file.seek(page_offset+8)
        for i in range(num_rows):
            cell_start_pos.append(read_big_endian(database_file, 2))
        for start_pos in cell_start_pos:
            record = read_record(database_file, start_pos+page_offset)
            # print(record.columns[col_index].col_value)
            response_list.append([record.columns[col_index].value for col_index in col_indexes])
    elif page_type == 5:
        # interior page - read the subpages a"nd push
        cell_start_pos = []
        database_file.seek(page_offset+12) # diff header sizes
        for i in range(num_rows):
            cell_start_pos.append(read_big_endian(database_file, 2))
        pointers = []
        keys = []
        for start_pos in cell_start_pos:
            database_file.seek(page_offset+start_pos)
            left_pointer = read_big_endian(database_file, 4)
            key = get_varint(database_file, False)
            pointers.append(left_pointer)
            keys.append(key)
        database_file.seek(page_offset+8)
        last_pointer = read_big_endian(database_file, 4)
        pointers.append(last_pointer)
        for pointer in pointers:
            accumulate_info(database_file, response_list, pointer, col_indexes)


command = command.replace("select", "SELECT")
command = command.replace("where", "WHERE")
command = command.replace("from", "FROM")

if command == ".dbinfo":
    with open(database_file_path, "rb") as database_file:
        # You can use print statements as follows for debugging, they'll be visible when running tests.
        print("Logs from your program will appear here!", file=sys.stderr)

        # stage 1
        database_file.seek(16)  # Skip the first 16 bytes of the header
        page_size = read_big_endian(database_file, 2)
        print(f"database page size: {page_size}")

        # get the number of tables (cells in page header)
        # 100 for db header and +3 in that
        database_file.seek(100+3)
        table_count = read_big_endian(database_file, 2)
        print(f"number of tables: {table_count}")
elif command == '.tables':
    for table in tables:
        print(table.columns[Sqlite_Schema.TABLE_NAME].value, end=" ")
elif "COUNT" in command or "count" in command:
    query_table_name = command.split(' ')[-1]
    right_rec = None
    for table in tables:
        if table.columns[Sqlite_Schema.TABLE_NAME].value == query_table_name:
            right_rec = table
            break
    # print(right_rec)
    with open(database_file_path, "rb") as database_file:
        database_file.seek(db_page_size*(right_rec.columns[Sqlite_Schema.ROOTPG].value-1))
        # shift to right offset
        database_file.seek(3, os.SEEK_CUR)
        rows = read_big_endian(database_file, 2)
        print(rows)
elif "where" in command or "WHERE" in command:
    # print(command)
    # cmd_parts = command.split(' ')
    searcher = command.split("WHERE")[1].strip()
    query_where_col, query_where_val = searcher.split(' = ')
    command = command.split("WHERE")[0].strip()
    # print(command)
    command = command.split("SELECT")[1].strip()
    query_col_names, query_table_name = command.split(" FROM ")
    query_col_names = [x.strip() for x in query_col_names.split(",")]
    query_where_val = query_where_val.replace("'", '')
    # print(query_col_names, query_table_name, query_where_col, query_where_val)
    response = search(query_table_name, query_col_names + [query_where_col])
    # print(response)
    response_filters = list(filter(lambda row: row[-1] == query_where_val, response))
    response_filters = list(map(lambda row: row[:-1], response_filters))
    # print(response_filters)
    for row in response_filters:
        print("|".join(str(v) for v in row))
elif "," in command:
    cmd_parts = command.split(' ')
    query_table_name = cmd_parts[-1]
    cmd_parts = cmd_parts[1:-2]
    query_col_names = [x.replace(',', '').strip() for x in cmd_parts]
    response = search(query_table_name, query_col_names)
    for row in response:
        print("|".join(row))
else:
    cmd_parts = command.split(' ')
    query_col_name = cmd_parts[1]
    query_table_name = cmd_parts[3]
    response = search(query_table_name, [query_col_name])
    for r in response:
        print(r[0])