# -*- coding: utf-8 -*-
"""自包含的 ip2region xdb 离线查询器（纯标准库，兼容 Python 3.8~3.15）。

来源于 ip2region 官方 binding/python 的 util.py + searcher.py，合并为单文件，
去掉了 ``import ip2region`` 的包依赖，因此无需 pip install 即可使用。
支持 xdb 2.0(IPv4) 与 3.0(IPv4/IPv6) 结构；采用 content 缓存模式，
首次加载整库到内存（约 11MB），后续查询零磁盘 IO。
"""

import io
import ipaddress

# xdb 结构常量
XDB_STRUCTURE_20 = 2
XDB_STRUCTURE_30 = 3
XDB_IPV4_ID = 4
XDB_IPV6_ID = 6
HEADER_INFO_LENGTH = 256
VECTOR_INDEX_COLS = 256
VECTOR_INDEX_SIZE = 8


def _le_uint32(buff, offset):
    return (
        (buff[offset] & 0xFF)
        | ((buff[offset + 1] << 8) & 0xFF00)
        | ((buff[offset + 2] << 16) & 0xFF0000)
        | ((buff[offset + 3] << 24) & 0xFF000000)
    )


def _le_uint16(buff, offset):
    return (buff[offset] & 0xFF) | ((buff[offset + 1] << 8) & 0xFF00)


def _v4_compare(ip1, buff, offset):
    """IPv4：输入为大端，xdb 索引为小端，需反向逐字节比较。"""
    j = offset + len(ip1) - 1
    for i in range(len(ip1)):
        a, b = ip1[i], buff[j]
        if a < b:
            return -1
        if a > b:
            return 1
        j -= 1
    return 0


def _v6_compare(ip1, buff, offset):
    ip2 = buff[offset:offset + len(ip1)]
    return (ip1 > ip2) - (ip1 < ip2)


class _Version:
    def __init__(self, vid, byte_num, index_size, cmp_fn):
        self.id = vid
        self.byte_num = byte_num
        self.index_size = index_size
        self._cmp = cmp_fn

    def compare(self, ip_bytes, buff, offset):
        return self._cmp(ip_bytes, buff, offset)


IPV4 = _Version(XDB_IPV4_ID, 4, 14, _v4_compare)
IPV6 = _Version(XDB_IPV6_ID, 16, 38, _v6_compare)


class XdbSearcher:
    """以 content 缓存模式查询 xdb 文件。"""

    def __init__(self, db_path):
        with io.open(db_path, "rb") as fh:
            self._buf = fh.read()
        if len(self._buf) <= HEADER_INFO_LENGTH:
            raise ValueError("xdb 文件过小或为空")
        header = self._buf[:HEADER_INFO_LENGTH]
        version = _le_uint16(header, 0)
        if version < XDB_STRUCTURE_20 or version > XDB_STRUCTURE_30:
            raise ValueError("不支持的 xdb 结构版本: %s" % version)
        if version < XDB_STRUCTURE_30:
            self.version = IPV4
        else:
            ip_ver = _le_uint16(header, 16)
            if ip_ver == XDB_IPV4_ID:
                self.version = IPV4
            elif ip_ver == XDB_IPV6_ID:
                self.version = IPV6
            else:
                raise ValueError("未知的 xdb IP 版本: %s" % ip_ver)

    def search(self, ip):
        """返回归属地字符串（如 '中国|0|山东省|济南市|联通'），未命中返回空串。"""
        try:
            ip_bytes = ipaddress.ip_address(ip).packed
        except ValueError:
            return ""
        if len(ip_bytes) != self.version.byte_num:
            return ""

        i0, i1 = ip_bytes[0], ip_bytes[1]
        idx = i0 * VECTOR_INDEX_COLS * VECTOR_INDEX_SIZE + i1 * VECTOR_INDEX_SIZE
        off = HEADER_INFO_LENGTH + idx
        if off + VECTOR_INDEX_SIZE > len(self._buf):
            return ""
        s_ptr = _le_uint32(self._buf, off)
        e_ptr = _le_uint32(self._buf, off + 4)
        if s_ptr == 0 or e_ptr == 0:
            return ""

        n = len(ip_bytes)
        d_bytes = n << 1
        index_size = self.version.index_size
        d_len = d_ptr = 0
        low, high = 0, (e_ptr - s_ptr) // index_size
        while low <= high:
            mid = (low + high) >> 1
            ptr = s_ptr + mid * index_size
            if ptr + index_size > len(self._buf):
                break
            if self.version.compare(ip_bytes, self._buf, ptr) < 0:
                high = mid - 1
            elif self.version.compare(ip_bytes, self._buf, ptr + n) > 0:
                low = mid + 1
            else:
                d_len = _le_uint16(self._buf, ptr + d_bytes)
                d_ptr = _le_uint32(self._buf, ptr + d_bytes + 2)
                break

        if d_len == 0 or d_ptr + d_len > len(self._buf):
            return ""
        return self._buf[d_ptr:d_ptr + d_len].decode("utf-8", "ignore")
