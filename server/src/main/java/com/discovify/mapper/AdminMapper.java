package com.discovify.mapper;

import com.discovify.model.entity.Admin;
import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Select;

@Mapper
public interface AdminMapper extends BaseMapper<Admin> {
    @Select("""
            SELECT a.id AS adminId, a.username, u.password, a.user_id AS userId
            FROM tb_admin a JOIN tb_user u ON u.id=a.user_id
            WHERE a.username=#{username} AND u.status=0
            """)
    Admin forLogin(String username);

    @Select("SELECT user_id FROM tb_admin")
    Long ownerId();

}
