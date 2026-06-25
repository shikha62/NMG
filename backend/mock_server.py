import http.server
import json
import re
import sqlite3
import urllib.parse

class MockHandler(http.server.BaseHTTPRequestHandler):
    def get_db(self):
        conn = sqlite3.connect('database/database.sqlite')
        conn.row_factory = sqlite3.Row
        return conn

    def send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, PATCH, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, Accept, X-Requested-With')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode('utf-8'))

    def send_error_msg(self, message, status=404):
        self.send_json({"error": message}, status)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, PATCH, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, Accept, X-Requested-With')
        self.end_headers()

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        path = url.path

        # GET /api/boards
        if path == '/api/boards':
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM boards")
                boards = [dict(row) for row in cursor.fetchall()]
                for b in boards:
                    cursor.execute("SELECT * FROM members WHERE board_id = ?", (b['id'],))
                    b['members'] = [dict(row) for row in cursor.fetchall()]
                conn.close()
                self.send_json(boards)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        # GET /api/boards/{id}
        match = re.match(r'^/api/boards/(\d+)$', path)
        if match:
            board_id = int(match.group(1))
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM boards WHERE id = ?", (board_id,))
                board_row = cursor.fetchone()
                if not board_row:
                    conn.close()
                    self.send_error_msg("Board not found", 404)
                    return
                board = dict(board_row)
                cursor.execute("SELECT * FROM members WHERE board_id = ?", (board_id,))
                board['members'] = [dict(row) for row in cursor.fetchall()]
                
                cursor.execute("SELECT * FROM lists WHERE board_id = ? ORDER BY position", (board_id,))
                lists = [dict(row) for row in cursor.fetchall()]
                
                for lst in lists:
                    cursor.execute("SELECT * FROM cards WHERE list_id = ? ORDER BY position", (lst['id'],))
                    cards = [dict(row) for row in cursor.fetchall()]
                    for card in cards:
                        cursor.execute("""
                            SELECT t.* FROM tags t
                            JOIN card_tag ct ON t.id = ct.tag_id
                            WHERE ct.card_id = ?
                        """, (card['id'],))
                        card['tags'] = [dict(row) for row in cursor.fetchall()]
                        
                        cursor.execute("""
                            SELECT m.* FROM members m
                            JOIN card_member cm ON m.id = cm.member_id
                            WHERE cm.card_id = ?
                        """, (card['id'],))
                        card['members'] = [dict(row) for row in cursor.fetchall()]
                    lst['cards'] = cards
                board['lists'] = lists
                conn.close()
                self.send_json(board)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        # GET /api/boards/{id}/lists
        match = re.match(r'^/api/boards/(\d+)/lists$', path)
        if match:
            board_id = int(match.group(1))
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM lists WHERE board_id = ? ORDER BY position", (board_id,))
                lists = [dict(row) for row in cursor.fetchall()]
                for lst in lists:
                    cursor.execute("SELECT * FROM cards WHERE list_id = ? ORDER BY position", (lst['id'],))
                    cards = [dict(row) for row in cursor.fetchall()]
                    for card in cards:
                        cursor.execute("SELECT t.* FROM tags t JOIN card_tag ct ON t.id = ct.tag_id WHERE ct.card_id = ?", (card['id'],))
                        card['tags'] = [dict(row) for row in cursor.fetchall()]
                        cursor.execute("SELECT m.* FROM members m JOIN card_member cm ON m.id = cm.member_id WHERE cm.card_id = ?", (card['id'],))
                        card['members'] = [dict(row) for row in cursor.fetchall()]
                    lst['cards'] = cards
                conn.close()
                self.send_json(lists)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        # GET /api/lists/{id}/cards
        match = re.match(r'^/api/lists/(\d+)/cards$', path)
        if match:
            list_id = int(match.group(1))
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM cards WHERE list_id = ? ORDER BY position", (list_id,))
                cards = [dict(row) for row in cursor.fetchall()]
                for card in cards:
                    cursor.execute("SELECT t.* FROM tags t JOIN card_tag ct ON t.id = ct.tag_id WHERE ct.card_id = ?", (card['id'],))
                    card['tags'] = [dict(row) for row in cursor.fetchall()]
                    cursor.execute("SELECT m.* FROM members m JOIN card_member cm ON m.id = cm.member_id WHERE cm.card_id = ?", (card['id'],))
                    card['members'] = [dict(row) for row in cursor.fetchall()]
                conn.close()
                self.send_json(cards)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        self.send_error_msg("Not Found", 404)

    def do_POST(self):
        url = urllib.parse.urlparse(self.path)
        path = url.path
        content_length = int(self.headers.get('Content-Length', 0))
        body_data = self.rfile.read(content_length)
        body = json.loads(body_data.decode('utf-8')) if body_data else {}

        # POST /api/boards
        if path == '/api/boards':
            name = body.get('name')
            description = body.get('description', '')
            if not name:
                self.send_error_msg("Name is required", 400)
                return
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("INSERT INTO boards (name, description, created_at, updated_at) VALUES (?, ?, datetime('now'), datetime('now'))", (name, description))
                conn.commit()
                board_id = cursor.lastrowid
                cursor.execute("SELECT * FROM boards WHERE id = ?", (board_id,))
                board = dict(cursor.fetchone())
                board['members'] = []
                conn.close()
                self.send_json(board, 201)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        # POST /api/boards/{id}/lists
        match = re.match(r'^/api/boards/(\d+)/lists$', path)
        if match:
            board_id = int(match.group(1))
            name = body.get('name')
            if not name:
                self.send_error_msg("Name is required", 400)
                return
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("SELECT MAX(position) FROM lists WHERE board_id = ?", (board_id,))
                max_pos = cursor.fetchone()[0]
                position = (max_pos or 0) + 1
                cursor.execute("INSERT INTO lists (board_id, name, position, created_at, updated_at) VALUES (?, ?, ?, datetime('now'), datetime('now'))", (board_id, name, position))
                conn.commit()
                list_id = cursor.lastrowid
                cursor.execute("SELECT * FROM lists WHERE id = ?", (list_id,))
                lst = dict(cursor.fetchone())
                lst['cards'] = []
                conn.close()
                self.send_json(lst, 201)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        # POST /api/lists/{id}/cards
        match = re.match(r'^/api/lists/(\d+)/cards$', path)
        if match:
            list_id = int(match.group(1))
            title = body.get('title')
            if not title:
                self.send_error_msg("Title is required", 400)
                return
            description = body.get('description', '')
            due_date = body.get('due_date', None)
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("SELECT MAX(position) FROM cards WHERE list_id = ?", (list_id,))
                max_pos = cursor.fetchone()[0]
                position = (max_pos or 0) + 1
                cursor.execute("""
                    INSERT INTO cards (list_id, title, description, position, due_date, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))
                """, (list_id, title, description, position, due_date))
                conn.commit()
                card_id = cursor.lastrowid
                cursor.execute("SELECT * FROM cards WHERE id = ?", (card_id,))
                card = dict(cursor.fetchone())
                card['tags'] = []
                card['members'] = []
                conn.close()
                self.send_json(card, 201)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        # POST /api/cards/{id}/tags
        match = re.match(r'^/api/cards/(\d+)/tags$', path)
        if match:
            card_id = int(match.group(1))
            name = body.get('name')
            color = body.get('color')
            if not name or not color:
                self.send_error_msg("Name and color are required", 400)
                return
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("SELECT id, color FROM tags WHERE name = ?", (name,))
                tag_row = cursor.fetchone()
                if tag_row:
                    tag_id = tag_row['id']
                    if tag_row['color'] != color:
                        cursor.execute("UPDATE tags SET color = ?, updated_at = datetime('now') WHERE id = ?", (color, tag_id))
                else:
                    cursor.execute("INSERT INTO tags (name, color, created_at, updated_at) VALUES (?, ?, datetime('now'), datetime('now'))", (name, color))
                    tag_id = cursor.lastrowid
                
                cursor.execute("SELECT 1 FROM card_tag WHERE card_id = ? AND tag_id = ?", (card_id, tag_id))
                if not cursor.fetchone():
                    cursor.execute("INSERT INTO card_tag (card_id, tag_id) VALUES (?, ?)", (card_id, tag_id))
                
                conn.commit()

                # Return updated card
                cursor.execute("SELECT * FROM cards WHERE id = ?", (card_id,))
                card = dict(cursor.fetchone())
                cursor.execute("SELECT t.* FROM tags t JOIN card_tag ct ON t.id = ct.tag_id WHERE ct.card_id = ?", (card_id,))
                card['tags'] = [dict(row) for row in cursor.fetchall()]
                cursor.execute("SELECT m.* FROM members m JOIN card_member cm ON m.id = cm.member_id WHERE cm.card_id = ?", (card_id,))
                card['members'] = [dict(row) for row in cursor.fetchall()]
                conn.close()
                self.send_json(card)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        # POST /api/boards/{id}/members
        match = re.match(r'^/api/boards/(\d+)/members$', path)
        if match:
            board_id = int(match.group(1))
            name = body.get('name')
            email = body.get('email')
            if not name or not email:
                self.send_error_msg("Name and email are required", 400)
                return
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM members WHERE board_id = ? AND email = ?", (board_id, email))
                member_row = cursor.fetchone()
                if member_row:
                    member = dict(member_row)
                else:
                    cursor.execute("INSERT INTO members (board_id, name, email, created_at, updated_at) VALUES (?, ?, ?, datetime('now'), datetime('now'))", (board_id, name, email))
                    conn.commit()
                    member_id = cursor.lastrowid
                    cursor.execute("SELECT * FROM members WHERE id = ?", (member_id,))
                    member = dict(cursor.fetchone())
                conn.close()
                self.send_json(member, 201)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        # POST /api/cards/{id}/assign
        match = re.match(r'^/api/cards/(\d+)/assign$', path)
        if match:
            card_id = int(match.group(1))
            member_id = body.get('member_id')
            action = body.get('action', 'assign')
            if not member_id:
                self.send_error_msg("Member ID is required", 400)
                return
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("SELECT 1 FROM card_member WHERE card_id = ? AND member_id = ?", (card_id, member_id))
                exists = cursor.fetchone() is not None

                if action == 'unassign':
                    if exists:
                        cursor.execute("DELETE FROM card_member WHERE card_id = ? AND member_id = ?", (card_id, member_id))
                elif action == 'assign':
                    if not exists:
                        cursor.execute("INSERT INTO card_member (card_id, member_id) VALUES (?, ?)", (card_id, member_id))
                else: # toggle
                    if exists:
                        cursor.execute("DELETE FROM card_member WHERE card_id = ? AND member_id = ?", (card_id, member_id))
                    else:
                        cursor.execute("INSERT INTO card_member (card_id, member_id) VALUES (?, ?)", (card_id, member_id))
                conn.commit()

                cursor.execute("SELECT * FROM cards WHERE id = ?", (card_id,))
                card = dict(cursor.fetchone())
                cursor.execute("SELECT t.* FROM tags t JOIN card_tag ct ON t.id = ct.tag_id WHERE ct.card_id = ?", (card_id,))
                card['tags'] = [dict(row) for row in cursor.fetchall()]
                cursor.execute("SELECT m.* FROM members m JOIN card_member cm ON m.id = cm.member_id WHERE cm.card_id = ?", (card_id,))
                card['members'] = [dict(row) for row in cursor.fetchall()]
                conn.close()
                self.send_json(card)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        self.send_error_msg("Not Found", 404)

    def do_PUT(self):
        url = urllib.parse.urlparse(self.path)
        path = url.path
        content_length = int(self.headers.get('Content-Length', 0))
        body_data = self.rfile.read(content_length)
        body = json.loads(body_data.decode('utf-8')) if body_data else {}

        # PUT /api/lists/{id}
        match = re.match(r'^/api/lists/(\d+)$', path)
        if match:
            list_id = int(match.group(1))
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                fields = []
                values = []
                if 'name' in body:
                    fields.append("name = ?")
                    values.append(body['name'])
                if 'position' in body:
                    fields.append("position = ?")
                    values.append(body['position'])
                if fields:
                    values.append(list_id)
                    cursor.execute(f"UPDATE lists SET {', '.join(fields)}, updated_at = datetime('now') WHERE id = ?", tuple(values))
                    conn.commit()
                cursor.execute("SELECT * FROM lists WHERE id = ?", (list_id,))
                lst = dict(cursor.fetchone())
                conn.close()
                self.send_json(lst)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        # PUT /api/cards/{id}
        match = re.match(r'^/api/cards/(\d+)$', path)
        if match:
            card_id = int(match.group(1))
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                fields = []
                values = []
                for f in ['title', 'description', 'due_date']:
                    if f in body:
                        fields.append(f"{f} = ?")
                        values.append(body[f])
                if fields:
                    values.append(card_id)
                    cursor.execute(f"UPDATE cards SET {', '.join(fields)}, updated_at = datetime('now') WHERE id = ?", tuple(values))
                    conn.commit()
                
                cursor.execute("SELECT * FROM cards WHERE id = ?", (card_id,))
                card = dict(cursor.fetchone())
                cursor.execute("SELECT t.* FROM tags t JOIN card_tag ct ON t.id = ct.tag_id WHERE ct.card_id = ?", (card_id,))
                card['tags'] = [dict(row) for row in cursor.fetchall()]
                cursor.execute("SELECT m.* FROM members m JOIN card_member cm ON m.id = cm.member_id WHERE cm.card_id = ?", (card_id,))
                card['members'] = [dict(row) for row in cursor.fetchall()]
                conn.close()
                self.send_json(card)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        self.send_error_msg("Not Found", 404)

    def do_PATCH(self):
        url = urllib.parse.urlparse(self.path)
        path = url.path
        content_length = int(self.headers.get('Content-Length', 0))
        body_data = self.rfile.read(content_length)
        body = json.loads(body_data.decode('utf-8')) if body_data else {}

        # PATCH /api/cards/{id}/move
        match = re.match(r'^/api/cards/(\d+)/move$', path)
        if match:
            card_id = int(match.group(1))
            new_list_id = int(body.get('list_id'))
            new_position = int(body.get('position'))
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("SELECT list_id, position FROM cards WHERE id = ?", (card_id,))
                card_row = cursor.fetchone()
                if not card_row:
                    conn.close()
                    self.send_error_msg("Card not found", 404)
                    return
                old_list_id = card_row['list_id']
                
                # Shift position of cards in target list
                cursor.execute("UPDATE cards SET position = position + 1 WHERE list_id = ? AND position >= ?", (new_list_id, new_position))
                # Update this card
                cursor.execute("UPDATE cards SET list_id = ?, position = ?, updated_at = datetime('now') WHERE id = ?", (new_list_id, new_position, card_id))
                
                # Resequence old list if it changed
                if old_list_id != new_list_id:
                    cursor.execute("SELECT id FROM cards WHERE list_id = ? ORDER BY position", (old_list_id,))
                    for idx, row in enumerate(cursor.fetchall()):
                        cursor.execute("UPDATE cards SET position = ? WHERE id = ?", (idx + 1, row['id']))
                
                # Resequence new list
                cursor.execute("SELECT id FROM cards WHERE list_id = ? ORDER BY position", (new_list_id,))
                for idx, row in enumerate(cursor.fetchall()):
                    cursor.execute("UPDATE cards SET position = ? WHERE id = ?", (idx + 1, row['id']))
                
                conn.commit()

                cursor.execute("SELECT * FROM cards WHERE id = ?", (card_id,))
                card = dict(cursor.fetchone())
                cursor.execute("SELECT t.* FROM tags t JOIN card_tag ct ON t.id = ct.tag_id WHERE ct.card_id = ?", (card_id,))
                card['tags'] = [dict(row) for row in cursor.fetchall()]
                cursor.execute("SELECT m.* FROM members m JOIN card_member cm ON m.id = cm.member_id WHERE cm.card_id = ?", (card_id,))
                card['members'] = [dict(row) for row in cursor.fetchall()]
                conn.close()
                self.send_json(card)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        self.send_error_msg("Not Found", 404)

    def do_DELETE(self):
        url = urllib.parse.urlparse(self.path)
        path = url.path

        # DELETE /api/boards/{id}
        match = re.match(r'^/api/boards/(\d+)$', path)
        if match:
            board_id = int(match.group(1))
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("DELETE FROM boards WHERE id = ?", (board_id,))
                conn.commit()
                conn.close()
                self.send_json({"message": "Board deleted successfully"})
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        # DELETE /api/lists/{id}
        match = re.match(r'^/api/lists/(\d+)$', path)
        if match:
            list_id = int(match.group(1))
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("DELETE FROM lists WHERE id = ?", (list_id,))
                conn.commit()
                conn.close()
                self.send_json({"message": "List deleted successfully"})
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        # DELETE /api/cards/{id}
        match = re.match(r'^/api/cards/(\d+)$', path)
        if match:
            card_id = int(match.group(1))
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("DELETE FROM cards WHERE id = ?", (card_id,))
                conn.commit()
                conn.close()
                self.send_json({"message": "Card deleted successfully"})
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        # DELETE /api/cards/{id}/tags/{tagId}
        match = re.match(r'^/api/cards/(\d+)/tags/(\d+)$', path)
        if match:
            card_id = int(match.group(1))
            tag_id = int(match.group(2))
            try:
                conn = self.get_db()
                cursor = conn.cursor()
                cursor.execute("DELETE FROM card_tag WHERE card_id = ? AND tag_id = ?", (card_id, tag_id))
                conn.commit()
                
                cursor.execute("SELECT * FROM cards WHERE id = ?", (card_id,))
                card = dict(cursor.fetchone())
                cursor.execute("SELECT t.* FROM tags t JOIN card_tag ct ON t.id = ct.tag_id WHERE ct.card_id = ?", (card_id,))
                card['tags'] = [dict(row) for row in cursor.fetchall()]
                cursor.execute("SELECT m.* FROM members m JOIN card_member cm ON m.id = cm.member_id WHERE cm.card_id = ?", (card_id,))
                card['members'] = [dict(row) for row in cursor.fetchall()]
                conn.close()
                self.send_json(card)
            except Exception as e:
                self.send_error_msg(str(e), 500)
            return

        self.send_error_msg("Not Found", 404)

if __name__ == '__main__':
    server_address = ('', 8000)
    httpd = http.server.HTTPServer(server_address, MockHandler)
    print("Serving mock backend on port 8000...")
    httpd.serve_forever()
